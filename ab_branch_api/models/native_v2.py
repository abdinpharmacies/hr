import hashlib
import json
import logging
import math
import requests
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .routing import api_request, current_request, request_store


_logger = logging.getLogger(__name__)
_CALL_CENTER_PROMOTION_DB_SERIAL = 1


class _CustomerReplicationUnavailable(Exception):
    """Central could not be reached while preparing a sale."""


class BranchNativeApi(models.AbstractModel):
    _inherit = 'ab_branch_api'

    def _native_store(self, write=False, kind='sale'):
        store = request_store(self)
        self._business_permissions(kind, post=write)
        self.env['ab_sales_inventory']._sales_stock_scope(store)
        if write:
            scope = current_request(self)
            call_center_request = bool(
                scope and scope.store_id == store.id and scope.user_id == self.env.uid
                and self.env.user.active and not self.env.user.share
                and self.env.user.has_group('base.group_user')
                and self.env.user.has_group('ab_sales.group_call_center')
            )
            if not call_center_request:
                self.env['ab_sales_inventory']._sales_stock_operator(store)
            if not self._native_stock_ready(store):
                raise UserError(_('Native branch stock and cashier must be ready before posting.'))
        return store

    def _native_customer(self, reference, *, for_sale=False):
        if reference is False:
            return self.env['ab_customer']
        if not isinstance(reference, dict) or set(reference) not in (
                {'branch_customer_id'}, {'branch_customer_id', 'code'}):
            raise UserError(_('A stable customer reference is required.'))
        customer_id = reference['branch_customer_id']
        code = reference.get('code')
        if (type(customer_id) is not int or not 0 < customer_id < 2**31
                or ('code' in reference and (not isinstance(code, str) or not code.strip() or len(code) > 16))):
            raise UserError(_('A stable customer reference is required.'))

        Customer = self.env['ab_customer']
        if for_sale and not Customer.browse(customer_id).exists():
            Customer.check_access('read')
            try:
                self._import_central_customer(customer_id, code, for_sale=True)
            except requests.RequestException as error:
                raise _CustomerReplicationUnavailable from error

        # Resolve in the caller's environment even after a privileged import.
        customer = self._native_choices('ab_customer', [customer_id],
                                        _('The customer is missing or ambiguous on this branch.'),
                                        allow_archived=True)
        if code is not None and customer.code != code:
            raise UserError(_('The customer ID and code do not match on this branch. Review the customer before posting.'))
        return customer

    def _native_stock_ready(self, store):
        inventory = self.env['ab_sales_inventory']
        cashier = self.env['ab_sales_cashier_header']
        if not {'sale_id', 'return_id', 'entry_type', 'state'} <= cashier._fields.keys():
            return False
        if not inventory._offline_client():
            return False
        destination = store.sudo().sales_stock_destination
        if destination and destination != inventory._offline_destination():
            return False
        return self._native_local_stock_ready(store)

    def _native_local_stock_ready(self, store):
        return bool(store.sudo().sales_stock_epoch or self.env['ab_inventory'].sudo().search_count(
            fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
            & fields.Domain('source_id.res_id', '>', 0), limit=1))

    def _native_operation(self, store, token, kind):
        operation = self._operation(store, token, kind)
        self._retain_operation_locks()
        return operation

    def _retain_operation_locks(self):
        for lock in current_request(self).operation_locks:
            self.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', (lock,))

    def _native_employee(self, reference):
        return self._native_choices('ab_hr_employee', [reference],
                                    _('A stable employee reference is required.'))

    def _native_cashier_entry(self, header, entry_type):
        field = 'sale_id' if entry_type == 'payment' else 'return_id'
        entries = self.env['ab_sales_cashier_header'].sudo().search(
            fields.Domain(field, '=', header.id)
            & fields.Domain('store_id', '=', header.store_id.id)
            & fields.Domain('entry_type', '=', entry_type)
            & fields.Domain('state', '=', 'posted'), limit=2,
        )
        if len(entries) > 1:
            raise UserError(_('The cashier entry is ambiguous.'))
        return entries

    def _native_result(self, operation, db_serial):
        store = request_store(self)
        model = 'ab_sales_header' if operation.kind == 'sale' else 'ab_sales_return_header'
        header = self.env[model].browse(operation.record_id).exists() if operation.record_id else self.env[model]
        if not header:
            token_field = 'pos_client_token' if operation.kind == 'sale' else 'return_client_token'
            matches = self.env[model].with_context(active_test=False).search(
                fields.Domain(token_field, '=', operation.token)
                & fields.Domain('store_id', '=', store.id)
                & fields.Domain('is_callcenter_order', '=', True), limit=2,
            )
            if len(matches) > 1:
                raise UserError(_('The stored bill does not match the authorized branch operation.'))
            header = matches
        if header:
            header.check_access('read')
            if header.store_id != store or not header.is_callcenter_order:
                raise AccessError(_('The stored bill does not match the authorized branch operation.'))
            if operation.kind == 'sale' and header.pos_client_token != operation.token:
                raise AccessError(_('The stored bill does not match the authorized branch operation.'))
            if operation.kind == 'return' and header.return_client_token != operation.token:
                raise AccessError(_('The stored return does not match the authorized branch operation.'))
        cashier = self._native_cashier_entry(header, 'payment' if operation.kind == 'sale' else 'refund') if header else False
        posted = bool(header and header.posted_at)
        status = 'saved' if posted and cashier and header.status == 'saved' else 'pending' if posted else (
            'rejected' if operation.state == 'rejected' else 'unknown')
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'token': operation.token, 'request_revision': operation.request_revision,
                'branch_sale_id': header.id if header and operation.kind == 'sale' else 0,
                'branch_return_id': header.id if header and operation.kind == 'return' else 0,
                'status': status, 'stock_sync_state': header.sync_state if posted else False,
                'cashier_entry_id': cashier.id if cashier else 0,
                'message': operation.message or '',
                'can_edit': status == 'rejected', 'can_retry': status == 'unknown'}

    @api.model
    @api.readonly
    @api_request
    def get_stock_snapshot_v2(self, db_serial, product_ids, *, store_id=None, stock_group_version=1):
        store = self._native_store()
        if not self._native_local_stock_ready(store):
            raise UserError(_('Native branch stock and cashier must be ready before posting.'))
        if (type(stock_group_version) is not int or stock_group_version not in (1, 2)
                or not isinstance(product_ids, list) or len(product_ids) > 200):
            raise UserError(_('Invalid native sale line.'))
        products = self._native_choices('ab_product', product_ids, _('Invalid native sale line.'))
        payloads = self.env['ab_sales_inventory']._sales_stock_payloads(store, products)
        rows = []
        for product in products:
            stock = payloads[product.id]
            data = stock['data']
            batches = [
                {'branch_batch_id': row['source_id'], 'qty': row['qty'],
                 'price': row['price'], 'expires_on': row['exp_date']}
                for row in data
            ]
            result = {'product_id': product.id, 'balance': sum(row['qty'] for row in data),
                      'unit_factor': product.uom_id.factor, 'batches': batches}
            if stock_group_version == 2:
                for batch, row in zip(batches, data):
                    batch['package'] = row['package']
                result['balance_uom_id'] = product.uom_id.id
                if any(row['package'] and row['package']['id'] != product.uom_id.id for row in data):
                    result['balance'] = None
                result['stock_options'] = self.env['ab_sales_pos_api']._available_prices_from_inventory(product, stock)
            rows.append(result)
        response = {**self._identity(store, db_serial), 'contract_version': 2,
                    'sales_stock_groups': True, 'data': rows,
                    'fetched_at': fields.Datetime.to_string(fields.Datetime.now())}
        if stock_group_version == 2:
            response['stock_group_version'] = 2
        return response

    @api.model
    @api.readonly
    @api_request
    def get_sale_options_v2(self, db_serial, requested=None, *, store_id=None):
        store = self._native_store()
        requested = requested or {}
        if not isinstance(requested, dict) or set(requested) - {
                'ab_contract', 'ab_doctor', 'ab_promo_program', 'ab_sales_channel'}:
            raise UserError(_('Invalid branch sale option.'))
        options = {model: [{'branch_id': self._native_choice(model, record_id).id}]
                   for model, record_id in requested.items()}
        return {**self._identity(store, db_serial), 'contract_version': 2, 'options': options}

    @api.model
    @api.readonly
    @api_request
    def lookup_customer_v2(self, db_serial, customer_id, *, store_id=None):
        store = self._native_store()
        customer = self._native_customer({'branch_customer_id': customer_id})
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'customer': {'branch_customer_id': customer.id}}

    def _import_central_customer(self, central_id, code, phone=None, store=None, *, for_sale=False):
        if 'ab_odoo_replication' not in self.env.registry:
            raise UserError(_('Install the Branch replication service before selecting this customer.'))
        params = self.env['ir.config_parameter'].sudo()
        if (params.get_param('ab_sales.central_url', '').strip().rstrip('/')
                != params.get_param('ab_odoo_replication.central_url', '').strip().rstrip('/')
                or params.get_param('ab_sales.central_db', '').strip()
                != params.get_param('ab_odoo_replication.central_db', '').strip()):
            raise UserError(_('Branch Central sales and replication connections must use the same database.'))
        from odoo.addons.ab_odoo_replication.models.replication_connection import ReplicationJSON2Connection
        replication = self.env['ab_odoo_replication'].sudo()
        connection = ReplicationJSON2Connection(replication.env)
        if for_sale:
            rows = connection.execute_kw('ab_customer', 'search_read', [[('id', '=', central_id)]], {
                'fields': ['id', 'code', 'active'], 'context': {'active_test': False}, 'limit': 1,
            })
        else:
            rows = connection.execute_kw('ab_customer', 'read', [[central_id]], {
                'fields': ['id', 'code', 'active', 'default_store_id', 'mobile_phone', 'work_phone', 'delivery_phone'],
                'context': {'active_test': False},
            })
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or type(rows[0].get('id')) is not int or rows[0]['id'] != central_id):
            raise UserError(_('Central customer reference changed.'))
        source = rows[0]
        if for_sale and code is None:
            code = source.get('code')
        if not isinstance(code, str) or not code.strip() or len(code) > 16 or source.get('code') != code:
            raise UserError(_('Central customer reference changed.'))
        assigned_store = source.get('default_store_id')
        if (source.get('active') is not True or (store and assigned_store and assigned_store[0] != store.id)
                or (not for_sale and phone not in {
                    source.get('mobile_phone'), source.get('work_phone'), source.get('delivery_phone')})):
            raise UserError(_('Central customer is inactive or belongs to another store.'))
        Customer = replication.env['ab_customer'].with_context(active_test=False)
        occupied = Customer.browse(central_id).exists()
        if occupied and occupied.code != code:
            raise UserError(_('Central customer ID is occupied by another customer.'))
        same_code = Customer.search(fields.Domain('code', '=', code), limit=2)
        if same_code and (len(same_code) != 1 or same_code.id != central_id):
            raise UserError(_('Central customer code is occupied by another customer.'))
        Cursor = replication.env['ab_odoo_replication_log']
        cursor = Cursor.search(fields.Domain('model_name', '=', 'ab_customer'), limit=1)
        if cursor:
            cursor.lock_for_update()
            previous = {name: cursor[name] for name in ('last_write_date', 'last_id', 'last_run')}
        with self.env.cr.savepoint():
            replication.replicate_model('ab_customer', commit=False, replicate_all=True,
                                        extra_domain=[('id', '=', central_id)])
            imported = Customer.browse(central_id).exists()
            if (not imported or not imported.active or imported.code != code
                    or (not for_sale and phone not in {
                        imported.mobile_phone, imported.work_phone, imported.delivery_phone})
                    or (store and imported.default_store_id and imported.default_store_id != store)):
                raise UserError(_('Central customer import could not be verified.'))
            if cursor:
                cursor.write(previous)
            else:
                Cursor.search(fields.Domain('model_name', '=', 'ab_customer')).unlink()
        return imported

    def _customer_registration_scope(self, token):
        store = self._native_store()
        if not (self.env.user.has_group('ab_sales.group_call_center')
                or self.env.user.has_group('ab_sales.group_sales_stock_operator')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Branch API access is required.'))
        self.env['ab_customer'].check_access('read')
        if not isinstance(token, str) or not 16 <= len(token) <= 128:
            raise UserError(_('Invalid customer request.'))
        return store

    def _customer_registration_result(self, store, db_serial, operation):
        identity = {**self._identity(store, db_serial), 'contract_version': 2}
        if not operation:
            return {**identity, 'status': 'not_found'}
        result = operation.result or {'status': 'registration_queued'}
        customer_id = result.get('central_customer_id')
        if not customer_id:
            return {**identity, **result}
        customer = self.env['ab_customer'].browse(customer_id).exists()
        customer.check_access('read')
        phone = (operation.request_payload or {}).get('phone')
        registration_status = result.get('registration_status') or result.get('status')
        if (customer and customer.active and customer.code == result['code']
                and phone in {customer.mobile_phone, customer.work_phone, customer.delivery_phone}
                and (registration_status != 'created' or not customer.default_store_id
                     or customer.default_store_id == store)):
            return {**identity, 'status': registration_status, 'central_customer_id': customer.id,
                    'branch_customer_id': customer.id, 'code': customer.code}
        return {**identity, 'status': 'replication_pending', 'central_customer_id': customer_id,
                'code': result['code'], 'message': result.get('message', '')}

    @api.model
    @api.readonly
    @api_request
    def get_customer_registration_v2(self, db_serial, token, *, store_id=None):
        store = self._customer_registration_scope(token)
        operation = self.env['ab_branch_api_operation'].sudo().search(
            fields.Domain('token', '=', token) & fields.Domain('kind', '=', 'customer')
            & fields.Domain('store_id', '=', store.id) & fields.Domain('user_id', '=', self.env.uid), limit=1)
        return self._customer_registration_result(store, db_serial, operation)

    def _register_customer_on_central(self, operation, store, details):
        # A lost HTTP response cannot roll back Central's registration. Commit
        # the outbox record first; the request's session lock survives commits.
        operation.write({'state': 'uncertain', 'result': {'status': 'confirmation_pending'}})
        self.env.cr.commit()
        try:
            with self.env.cr.savepoint():
                result = self.env['ab_sales_inventory']._sales_stock_rpc(
                    'register_customer', store=store.code, **details,
                )
        except (requests.ConnectTimeout, requests.exceptions.SSLError):
            operation.write({'state': 'retryable', 'result': {'status': 'registration_queued'}})
            return
        except requests.RequestException as error:
            http_status = error.response.status_code if error.response is not None else None
            if http_status in (401, 403):
                message = (_('Central authentication failed. Check the Branch Central database and API key.')
                           if http_status == 401 else
                           _('Central denied customer registration. Check Branch enrollment and API user permissions.'))
                operation.write({'state': 'retryable', 'result': {'status': 'registration_queued', 'message': message}})
            elif http_status in (400, 409, 422):
                operation.write({'state': 'rejected', 'result': {'status': 'registration_rejected',
                    'message': _('Central rejected the customer registration request.')}})
            return
        except (ValidationError, ValueError):
            # An unreadable response does not establish whether Central wrote.
            return
        except UserError as error:
            operation.write({'state': 'retryable', 'result': {
                'status': 'registration_queued', 'message': str(error)}})
            return
        if result.get('status') == 'conflict':
            operation.write({'state': 'rejected', 'result': {'status': 'registration_rejected',
                'message': _('Central has archived or multiple customers with this phone number. Ask an administrator to review them.')}})
            return
        central_id, code = result.get('id'), result.get('code')
        if (result.get('status') not in ('created', 'found') or type(central_id) is not int
                or central_id <= 0 or not isinstance(code, str) or not code):
            return
        operation.write({'state': 'retryable', 'result': {'status': 'replication_pending',
            'registration_status': result['status'], 'central_customer_id': central_id, 'code': code}})
        self.env.cr.commit()

    @api.model
    @api_request
    def register_customer_v2(self, db_serial, token, customer, *, store_id=None):
        store = self._customer_registration_scope(token)
        if (not isinstance(customer, dict) or set(customer) != {'name', 'phone', 'address', 'is_delivery'}
                or type(customer['is_delivery']) is not bool):
            raise UserError(_('Invalid customer request.'))
        details = self.env['ab_sales_pos_api']._validate_new_customer_payload(
            **{key: customer[key] for key in ('name', 'phone', 'address')})
        payload = dict(details, is_delivery=customer['is_delivery'])
        operation = self._operation(store, token, 'customer')
        if operation.request_payload and operation.request_payload != payload:
            raise UserError(_('The customer request token was already used with different data.'))
        if not operation.request_payload:
            operation.request_payload = payload
        if not (operation.result or {}).get('central_customer_id'):
            self._register_customer_on_central(operation, store, details)
        observed = self._customer_registration_result(store, db_serial, operation)
        if observed['status'] == 'replication_pending':
            receipt = operation.result
            try:
                with self.env.cr.savepoint():
                    self._import_central_customer(receipt['central_customer_id'], receipt['code'], details['phone'],
                                                  store if receipt.get('registration_status') == 'created' else False)
            except (UserError, requests.RequestException, ImportError, ValueError) as error:
                message = str(error) if isinstance(error, UserError) else _('Central customer import could not be verified.')
                operation.result = dict(receipt, message=message)
            observed = self._customer_registration_result(store, db_serial, operation)
        if observed['status'] in ('created', 'found'):
            operation.write({'state': 'done', 'result': observed})
        return observed

    @api.model
    @api.readonly
    @api_request
    def get_document_statuses_v2(self, db_serial, tokens, *, store_id=None):
        store = self._native_store()
        if not isinstance(tokens, list) or len(tokens) > 200 or any(
            not isinstance(token, str) or not 16 <= len(token) <= 128 for token in tokens
        ):
            raise UserError(_('Provide at most 200 valid request tokens.'))
        operations = self.env['ab_branch_api_operation'].sudo().search(
            fields.Domain('token', 'in', tokens)
            & fields.Domain('user_id', '=', self.env.uid)
            & fields.Domain('store_id', '=', store.id)
            & fields.Domain('sale_guard_version', '=', 2),
        )
        rows = {operation.token: self._native_result(operation, db_serial) for operation in operations}
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'data': [rows.get(token, {**self._identity(store, db_serial),
                                          'contract_version': 2, 'token': token, 'state': 'not_found',
                                          'status': 'unknown', 'request_revision': 0}) for token in tokens]}

    def _native_choices(self, model, ids, error, *, allow_archived=False):
        if model not in self.env.registry or any(type(value) is not int or value <= 0 for value in ids):
            raise UserError(error)
        ids = list(dict.fromkeys(ids))
        records = self.env[model].browse(ids).exists()
        if len(records) != len(ids):
            raise UserError(error)
        records.check_access('read')
        store = request_store(self)
        for record in records:
            if ((not allow_archived and 'active' in record._fields and not record.active)
                    or ('company_id' in record._fields and record.company_id
                        and record.company_id != store.company_id)
                    or ('store_id' in record._fields and record.store_id
                        and record.store_id != store)
                    or ('store_ids' in record._fields and record.store_ids
                        and store not in record.store_ids)):
                raise UserError(error)
        return records

    def _native_choice(self, model, branch_id):
        return self._native_choices(model, [branch_id], _('Invalid branch sale option.'))

    def _native_sale_header_values(self, payload, store, token):
        required = {'header', 'lines', 'customer', 'employee', 'choices'}
        if not isinstance(payload, dict) or not required <= payload.keys() or payload.keys() - required - {'audit'}:
            raise UserError(_('Invalid native sale payload.'))
        source = payload['header']
        if not isinstance(source, dict) or not isinstance(payload['choices'], dict):
            raise UserError(_('Invalid native sale payload.'))
        allowed = {'is_delivery', 'description', 'invoice_address', 'bill_customer_name',
                   'bill_customer_phone', 'bill_customer_address', 'total_invoice_discount',
                   'customer_insurance_name', 'customer_insurance_number', 'is_doctor_prescription',
                   'delivery_notify', 'delivery_instructions'}
        if set(source) - allowed or set(payload['choices']) - {
                'contract_id', 'doctor_id', 'promotion_id', 'sales_channel_id', 'employee_delivery_id'}:
            raise UserError(_('Unsupported native sale field.'))
        customer = self._native_customer(payload['customer'], for_sale=True)
        employee = self._native_employee(payload['employee'])
        header_fields = self.env['ab_sales_header']._fields
        if source.get('delivery_notify') and 'delivery_notify' not in header_fields:
            raise UserError(_('This branch does not support delivery notifications.'))
        if source.get('total_invoice_discount') and 'total_invoice_discount' not in header_fields:
            raise UserError(_('Unsupported native sale field.'))
        values = {name: value for name, value in source.items() if name in header_fields}
        values.update({'store_id': store.id, 'company_id': store.company_id.id,
                       'pos_client_token': token, 'customer_id': customer.id or False,
                       'employee_id': employee.id, 'status': 'prepending'})
        for field, model in (('contract_id', 'ab_contract'), ('doctor_id', 'ab_doctor'),
                             ('sales_channel_id', 'ab_sales_channel'), ('employee_delivery_id', 'ab_hr_employee')):
            if field in payload['choices']:
                if field not in self.env['ab_sales_header']._fields:
                    raise UserError(_('Branch module does not support field: %s') % field)
                values[field] = self._native_choice(model, payload['choices'][field]).id
        return values

    def _native_sale_stock_payload(self, source, product, stock_payload):
        """Keep caller intent separate from authoritative Branch stock rows."""
        has_group = 'selected_group' in source
        if not has_group and 'stock_mode' not in source:
            return stock_payload
        mode = source.get('stock_mode', 'stock')
        if mode not in ('stock', 'shortage') or (product.is_service and (has_group or mode == 'shortage')):
            raise UserError(_('Invalid native sale line.'))
        result = dict(stock_payload, stock_mode=mode, allocation_version=1)
        if has_group:
            group = source['selected_group']
            if mode != 'stock' or not isinstance(group, dict) or set(group) not in (
                    {'stock_price', 'expiry'}, {'stock_price', 'expiry', 'batch_id', 'revision'}):
                raise UserError(_('Invalid native sale line.'))
            if 'batch_id' in group and (
                    type(group['batch_id']) is not int or group['batch_id'] <= 0
                    or type(group['revision']) is not int or group['revision'] <= 0):
                raise UserError(_('Invalid native sale line.'))
            price, expiry = group['stock_price'], group['expiry']
            if type(price) not in (int, float):
                raise UserError(_('Invalid native sale line.'))
            try:
                price = float(price)
                if not math.isfinite(price) or price < 0:
                    raise ValueError()
                if expiry is not False and (
                    not isinstance(expiry, str) or fields.Date.to_string(fields.Date.to_date(expiry)) != expiry
                ):
                    raise ValueError()
            except (ValueError, OverflowError):
                raise UserError(_('Invalid native sale line.')) from None
            result['selected_group'] = dict(group, stock_price=price)
        return result

    def _native_sale_lines(self, payload, header):
        sources = payload['lines']
        if (not isinstance(sources, list) or not sources or len(sources) > 200
                or any(not isinstance(row, dict) for row in sources)):
            raise UserError(_('Provide sale lines for the branch request.'))
        products = self._native_choices('ab_product', [row.get('product_id') for row in sources],
                                        _('Invalid native sale line.'))
        units = self._native_choices('ab_product_uom', [row.get('uom_id') for row in sources],
                                     _('Branch product unit is missing or ambiguous.'))
        by_product = {product.id: product for product in products}
        by_unit = {unit.id: unit for unit in units}
        payloads = self.env['ab_sales_inventory']._sales_stock_payloads(header.store_id, products)
        values = []
        for source in sources:
            if set(source) - {'product_id', 'uom_id', 'qty_str', 'sell_price',
                              'target_sell_price', 'unavailable_reason', 'unavailable_reason_other',
                              'is_doctor_prescription_product', 'selected_group', 'stock_mode'}:
                raise UserError(_('Unsupported native sale line field.'))
            product = by_product[source['product_id']]
            unit = by_unit[source['uom_id']]
            stock_payload = self._native_sale_stock_payload(source, product, payloads[product.id])
            selection = stock_payload.get('selected_group') or {}
            if not math.isfinite(unit.factor) or unit.factor <= 0:
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            if 'batch_id' in selection:
                package = next((row['package'] for row in stock_payload['data']
                                if row['source_id'] == selection['batch_id']), {})
                if (not package or package['revision'] != selection['revision']
                        or package['id'] != unit.id or package['category'] != unit.category_id.id
                        or not math.isclose(package['factor'], unit.factor, rel_tol=0, abs_tol=1e-8)):
                    raise UserError(_('Branch product unit is missing or ambiguous.'))
            elif (unit.category_id != product.uom_category_id
                  or (product.only_default_sales_uom and unit != product.uom_id)):
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            price = source.get('sell_price')
            if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
                raise UserError(_('Invalid native sale price.'))
            if not isinstance(source.get('qty_str'), str) or not source['qty_str'].strip():
                raise UserError(_('Invalid native sale quantity.'))
            values.append({**{key: value for key, value in source.items()
                              if key in self.env['ab_sales_line']._fields and key not in ('selected_group', 'stock_mode')},
                           'header_id': header.id, 'product_id': product.id, 'uom_id': unit.id,
                           'inventory_json': stock_payload})
        return values

    def _native_prepare_sale(self, operation, payload, store):
        values = self._native_sale_header_values(payload, store, operation.token)
        existing = self.env['ab_sales_header'].browse(operation.record_id).exists() if operation.record_id else False
        if not existing:
            matches = self.env['ab_sales_header'].with_context(active_test=False).search(
                fields.Domain('pos_client_token', '=', operation.token)
                & fields.Domain('store_id', '=', store.id)
                & fields.Domain('is_callcenter_order', '=', True), limit=2,
            )
            if len(matches) > 1:
                raise AccessError(_('The stored bill does not match the authorized branch operation.'))
            existing = matches
        if existing:
            existing.check_access('write')
            if existing.store_id != store or existing.pos_client_token != operation.token or existing.status != 'rejected':
                raise AccessError(_('The stored bill does not match the authorized branch operation.'))
            existing._submission_records().line_ids.unlink()
            values.pop('pos_client_token')
            values.pop('status')
            existing._submission_records().write(values)
            header = existing
            operation.record_id = header.id
        else:
            header = self.env['ab_sales_header']._create_callcenter_order(values)
            operation.record_id = header.id
        audit = payload.get('audit', {})
        if (not isinstance(audit, dict) or set(audit) - {'pos_hr_device_uid', 'pos_hr_device_name', 'pos_hr_device_ip'}
                or any(not isinstance(value, str) or len(value) > 250 for value in audit.values())):
            raise UserError(_('Invalid sale metadata context.'))
        metadata = {'callcenter_operator': {'employee_id': payload['employee']}, **audit}
        program = None
        if 'promotion_id' in payload['choices']:
            if 'applied_program_ids' not in header._fields:
                raise UserError(_('Branch promotions are unavailable.'))
            program = self._native_choice('ab_promo_program', payload['choices']['promotion_id'])
            if program.replica_db_ids:
                # The native sale endpoint has already authorized this Call Center sale.
                origin = self._source_identity_values(_CALL_CENTER_PROMOTION_DB_SERIAL)
                metadata.update(origin, source_promotion_id=program.id)
        header._write_sale_metadata(metadata)
        self.env['ab_sales_line'].create(self._native_sale_lines(payload, header))
        if values.get('contract_id'):
            header._ab_contract_validate()
            header._ab_contract_validate_store_allowed(check_status=False)
        if program:
            header.applied_program_ids = [fields.Command.set(program.ids)]
            header.btn_apply_promotion()
            if program not in header.applied_program_ids:
                raise UserError(_('The branch promotion is not eligible for this sale.'))
        return header

    @api.model
    @api_request
    def submit_stock_sale(self, db_serial, token, payload, request_revision=1, *, store_id=None):
        store = self._native_store(write=True)
        if type(request_revision) is not int or request_revision < 1:
            raise UserError(_('A positive request revision is required.'))
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        operation = self._native_operation(store, token, 'sale')
        if operation.sale_guard_version not in (0, 2):
            raise UserError(_('An older request token cannot be submitted using the native contract.'))
        changed = bool(operation.payload_hash and operation.payload_hash != digest)
        if operation.payload_hash:
            if request_revision == operation.request_revision:
                if changed:
                    raise UserError(_('The request token was already used with different data.'))
            elif (request_revision != operation.request_revision + 1 or not changed
                  or operation.state != 'rejected'):
                raise UserError(_('Only a confirmed rejected bill can accept the next corrected revision.'))
        elif request_revision != 1:
            raise UserError(_('The first request revision must be one.'))
        if operation.state in ('done', 'uncertain', 'processing', 'rejected') and not changed:
            return self._native_result(operation, db_serial)
        operation.write({'sale_guard_version': 2, 'request_revision': request_revision,
                         'request_payload': payload, 'payload_hash': digest,
                         'state': 'processing', 'message': ''})
        try:
            with self.env.cr.savepoint():
                header = self._native_prepare_sale(operation, payload, store)
                auth = self.env['ab_sales_inventory']._employee_stock_context(store, 'submit')
                header.with_context(**auth).action_submit()
        except _CustomerReplicationUnavailable:
            operation.invalidate_recordset()
            operation.write({'state': 'retryable', 'message': _(
                'Customer replication is unavailable. Retry this bill when Central is reachable.')})
            return self._native_result(operation, db_serial)
        except (AccessError, UserError, ValidationError) as error:
            operation.invalidate_recordset()
            operation.write({'state': 'rejected', 'message': str(error)})
            return self._native_result(operation, db_serial)
        except Exception:
            operation.invalidate_recordset()
            _logger.exception('Native Branch sale submission failed for operation %s', operation.id)
            operation.write({'state': 'retryable', 'message': _('Reconcile this sale on the branch before retrying.')})
            return self._native_result(operation, db_serial)
        operation.write({'record_id': header.id, 'state': 'done', 'message': ''})
        return self._native_result(operation, db_serial)

    def _native_original_sale(self, store, sale_id):
        if type(sale_id) is not int or sale_id <= 0:
            raise UserError(_('A branch sale ID is required.'))
        sale = self.env['ab_sales_header'].browse(sale_id).exists()
        sale.check_access('read')
        if (not sale or sale.store_id != store or sale.company_id != store.company_id
                or sale.status != 'saved' or not sale.is_callcenter_order
                or not sale.posted_at
                or not self._native_cashier_entry(sale, 'payment')):
            raise AccessError(_('The settled branch sale does not belong to this store.'))
        return sale

    def _native_return_preview(self, sale, db_serial):
        sale._check_sales_return_source(check_window=False)
        Return = self.env['ab_sales_return_header']
        Return.check_access('read')
        sale.line_ids.check_access('read')
        sale.line_ids.product_id.check_access('read')
        sale.line_ids.uom_id.check_access('read')
        issued, previous = Return._sales_return_batch_evidence(sale)
        batches_by_line = Return._sales_return_batches_by_line(issued, sale)
        revisions = Return._return_batch_versions(sale, issued)
        ui = self.env['ab_sales_return_ui_api']
        returned = ui._return_posted_quantities(previous)
        outstanding = sale.sudo().without_stock_json or {}
        lines = []
        for line in sale.line_ids.sudo():
            facts = line.stock_evidence_json or {}
            factor = facts.get('factor')
            if not factor or 'price' not in facts:
                raise ValidationError(_('The original sale has no verified stock history.'))
            batches = [
                {'branch_batch_source_id': source.id,
                 'remaining_qty': float(
                      issued[(line.id, source.id)] * Decimal(str(source._stock_batch_revision(
                          sale.store_id, revisions.get((line.id, source.id), 1))['reference_per_piece']))
                     / Decimal(str(factor))),
                 'expires_on': fields.Date.to_string(source.exp_date) if source.exp_date else False}
                for source in batches_by_line.get(line.id, ())
            ]
            without_stock = outstanding.get(str(line.id), {}).get('qty', 0)
            if facts.get('group'):
                available = sum(batch['remaining_qty'] for batch in batches) + without_stock / factor
                batches = [{'branch_batch_source_id': 0, 'remaining_qty': available,
                            'expires_on': False, 'automatic_allocation': True}] if available else []
            elif without_stock:
                batches.append({'branch_batch_source_id': 0, 'remaining_qty': without_stock / factor,
                                'expires_on': False})
            lines.append({'branch_sale_line_id': line.id, 'product_id': line.product_id.id, 'uom_id': line.uom_id.id,
                          'unit_factor': factor, 'unit': facts['unit'], 'price': facts['price'],
                          'remaining_qty': ui._remaining_source_qty(line, factor, returned[line.id]),
                          'qty_sold': line.qty, 'batches': batches})
        return {**self._identity(sale.store_id, db_serial), 'contract_version': 2,
                'branch_sale_id': sale.id, 'lines': lines}

    @api.model
    @api.readonly
    @api_request
    def prepare_stock_return(self, db_serial, branch_sale_id, *, store_id=None):
        store = self._native_store(kind='return')
        sale = self._native_original_sale(store, branch_sale_id)
        return self._native_return_preview(sale, db_serial)

    @api.model
    @api_request
    def submit_stock_return(self, db_serial, branch_sale_id, token, lines, employee,
                            notes='', request_revision=1, *, store_id=None):
        store = self._native_store(write=True, kind='return')
        if (not isinstance(notes, str) or len(notes) > 4000 or not isinstance(lines, list) or not lines or len(lines) > 200
                or type(request_revision) is not int or request_revision < 1):
            raise UserError(_('Invalid native return payload.'))
        payload = {'branch_sale_id': branch_sale_id, 'lines': lines, 'employee': employee, 'notes': notes}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        operation = self._native_operation(store, token, 'return')
        if operation.sale_guard_version not in (0, 2):
            raise UserError(_('An older request token cannot be submitted using the native contract.'))
        changed = bool(operation.payload_hash and operation.payload_hash != digest)
        if operation.payload_hash:
            if request_revision == operation.request_revision:
                if changed:
                    raise UserError(_('The request token was already used with different data.'))
            elif request_revision != operation.request_revision + 1 or not changed or operation.state != 'rejected':
                raise UserError(_('Only a rejected draft return can accept the next corrected revision.'))
        elif request_revision != 1:
            raise UserError(_('The first request revision must be one.'))
        if operation.state in ('done', 'uncertain', 'processing', 'rejected') and not changed:
            return self._native_result(operation, db_serial)
        operation.write({'sale_guard_version': 2, 'request_revision': request_revision,
                         'request_payload': payload, 'payload_hash': digest,
                         'state': 'processing', 'message': ''})
        try:
            with self.env.cr.savepoint():
                sale = self._native_original_sale(store, branch_sale_id)
                self._native_employee(employee)
                sale.sudo()._lock_for_push()
                sale.invalidate_recordset()
                sale._check_sales_return_source()
                store._sales_ledger_lock()
                store._pin_record_sync_destination()
                auth = self.env['ab_sales_inventory']._employee_stock_context(store, 'return')
                Return = self.env['ab_sales_return_header'].with_context(**auth)._return_records()
                issued, previous = Return._sales_return_batch_evidence(sale)
                units = self._native_choices('ab_product_uom',
                    [row.get('uom_id') if isinstance(row, dict) else None for row in lines],
                    _('Branch product unit is missing or ambiguous.'))
                units_by_id = {unit.id: unit for unit in units}
                originals = {line.id: line for line in sale.line_ids}
                rows = []
                for row in lines:
                    if (not isinstance(row, dict) or set(row) != {
                            'branch_sale_line_id', 'branch_batch_source_id', 'qty', 'uom_id', 'unit_factor'}
                            or type(row['branch_sale_line_id']) is not int
                            or type(row['branch_batch_source_id']) is not int
                            or row['branch_batch_source_id'] < 0
                            or type(row['unit_factor']) not in (int, float)
                            or not math.isfinite(row['unit_factor']) or row['unit_factor'] <= 0):
                        raise UserError(_('Invalid native return line.'))
                    line = originals.get(row['branch_sale_line_id'])
                    unit = units_by_id[row['uom_id']]
                    # The factor is a quantity consistency check, never a lookup key.
                    if (not line or unit.category_id != line.uom_id.category_id
                            or not math.isclose(unit.factor, row['unit_factor'], rel_tol=0, abs_tol=1e-5)):
                        raise UserError(_('Branch product unit is missing or ambiguous.'))
                    rows.append({'line_id': line.id, 'uom_id': unit.id, 'qty': row['qty'],
                                 'batch_id': row['branch_batch_source_id'] or False})
                values = self.env['ab_sales_return_ui_api']._browser_return_lines(sale, rows, previous)
                header = Return._create_callcenter_order({
                    'store_id': store.id, 'origin_header_id': sale.id, 'status': 'pending',
                    'return_client_token': token, 'notes': notes.strip(), 'line_ids': values,
                    'total_sales_net': sale.posted_net_amount,
                })
                header._post_sales_stock_return(sale, issued, previous)
        except (AccessError, UserError, ValidationError) as error:
            operation.invalidate_recordset()
            operation.write({'state': 'rejected', 'message': str(error)})
            return self._native_result(operation, db_serial)
        except Exception:
            operation.invalidate_recordset()
            _logger.exception('Native Branch return submission failed for operation %s', operation.id)
            operation.write({'state': 'retryable', 'message': _('Reconcile this return on the branch before retrying.')})
            return self._native_result(operation, db_serial)
        operation.write({'record_id': header.id, 'state': 'done', 'message': ''})
        return self._native_result(operation, db_serial)


    @api.model
    @api.readonly
    @api_request
    def get_sales_day_v2(self, db_serial, sale_date, after=0, *, store_id=None):
        store = self._native_store()
        day = fields.Date.to_date(sale_date)
        timezone = ZoneInfo('Africa/Cairo')
        if not day or day >= datetime.now(timezone).date() or type(after) is not int or after < 0:
            raise UserError(_('Select a completed sales day and a valid page cursor.'))
        start = datetime.combine(day, time()).replace(tzinfo=timezone)
        stop = datetime.combine(day + timedelta(days=1), time()).replace(tzinfo=timezone)
        utc = ZoneInfo('UTC')
        records = self.env['ab_sales_line'].with_context(active_test=False).search(
            fields.Domain('id', '>', after)
            & fields.Domain('header_id.store_id', '=', store.id)
            & fields.Domain('header_id.status', 'in', ('pending', 'saved'))
            & fields.Domain('header_id.posted_at', '>=', start.astimezone(utc).replace(tzinfo=None))
            & fields.Domain('header_id.posted_at', '<', stop.astimezone(utc).replace(tzinfo=None)),
            order='id', limit=501)
        rows = []
        records[:500].product_id.check_access('read')
        for line in records[:500].sudo():
            facts = line.stock_evidence_json
            if not facts or not facts.get('product') or not facts.get('factor'):
                raise ValidationError(_('The original sale has no verified stock history.'))
            rows.append({'branch_line_id': line.id, 'product_id': line.product_id.id,
                         'quantity': line.qty * facts['factor']})
        return {**self._identity(store, db_serial), 'contract_version': 2, 'sale_date': str(day),
                'data': rows, 'next_after': rows[-1]['branch_line_id'] if len(records) > 500 else False}
