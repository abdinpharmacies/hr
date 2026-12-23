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
from odoo.addons.ab_sales.models.offline_sales import central_unreachable


_logger = logging.getLogger(__name__)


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

    def _native_unique(self, model, field, value, active=True):
        if not isinstance(value, str) or not value.strip():
            raise UserError(_('A stable branch reference is required.'))
        records = self.env[model].with_context(active_test=False).search(
            fields.Domain(field, '=', value.strip()), limit=2,
        )
        if len(records) != 1 or (active and 'active' in records._fields and not records.active):
            raise UserError(_('Branch reference is missing or ambiguous: %s') % model)
        records.check_access('read')
        return records

    def _native_customer(self, reference):
        if not reference:
            return self.env['ab_customer']
        if not isinstance(reference, dict) or len(reference) != 1:
            raise UserError(_('A stable customer reference is required.'))
        key, value = next(iter(reference.items()))
        store = request_store(self)
        if key == 'branch_customer_id' and type(value) is int and value > 0:
            customer = self.env['ab_customer'].browse(value).exists()
            customer.check_access('read')
            if customer and customer.active and (not customer.default_store_id or customer.default_store_id == store):
                return customer
        elif key == 'code':
            customer = self._native_unique('ab_customer', 'code', value)
            if not customer.default_store_id or customer.default_store_id == store:
                return customer
        raise UserError(_('The customer is missing or ambiguous on this branch.'))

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
        Employee = self.env['ab_hr_employee']
        if not isinstance(reference, dict) or set(reference) - {'accid', 'costcenter_code', 'operator'}:
            raise UserError(_('A stable employee reference is required.'))
        if not reference.get('operator') or any(
                not isinstance(value, str) or not value.strip() or len(value) > 250
                for value in reference.values()):
            raise UserError(_('A stable employee reference is required.'))
        domain = fields.Domain('active', '=', True)
        matches = Employee
        for key, field in (('accid', 'accid'), ('costcenter_code', 'costcenter_id.code')):
            if reference.get(key):
                matches = Employee.search(domain & fields.Domain(field, '=', reference[key]), limit=2)
                if len(matches) == 1:
                    return matches
        return Employee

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
    def get_stock_snapshot_v2(self, db_serial, product_codes, *, store_code=None):
        store = self._native_store()
        if not self._native_local_stock_ready(store):
            raise UserError(_('Native branch stock and cashier must be ready before posting.'))
        if not isinstance(product_codes, list) or len(product_codes) > 200 or any(
            not isinstance(code, str) or not code.strip() for code in product_codes
        ):
            raise UserError(_('Provide at most 200 product codes.'))
        codes = sorted(set(product_codes))
        products = self.env['ab_product'].search(fields.Domain('code', 'in', codes))
        if len(products) != len(codes) or set(products.mapped('code')) != set(codes):
            raise UserError(_('A product code is missing or ambiguous on this branch.'))
        products.check_access('read')
        payloads = self.env['ab_sales_inventory']._sales_stock_payloads(store, products)
        rows = []
        for product in products:
            data = payloads[product.id]['data']
            rows.append({'product_code': product.code, 'balance': sum(row['qty'] for row in data),
                         'unit_factor': product.uom_id.factor, 'batches': [
                             {'branch_batch_id': row['source_id'], 'qty': row['qty'],
                              'price': row['price'], 'expires_on': row['exp_date']}
                             for row in data]})
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'data': rows, 'fetched_at': fields.Datetime.to_string(fields.Datetime.now())}

    @api.model
    @api.readonly
    @api_request
    def get_sale_options_v2(self, db_serial, requested=None, *, store_code=None):
        store = self._native_store()
        requested = requested or {}
        if not isinstance(requested, dict) or set(requested) - {
                'ab_contract', 'ab_doctor', 'ab_promo_program', 'ab_sales_channel'}:
            raise UserError(_('Invalid branch sale option.'))
        options = {}
        for model, reference in requested.items():
            if not isinstance(reference, dict) or set(reference) != {'field', 'value'}:
                raise UserError(_('Invalid branch sale option.'))
            field, value = reference['field'], reference['value']
            if field not in ('code', 'name') or not isinstance(value, str) or not value.strip():
                raise UserError(_('Invalid branch sale option.'))
            if model not in self.env.registry:
                options[model] = []
                continue
            Model = self.env[model]
            if field not in Model._fields:
                options[model] = []
                continue
            domain = fields.Domain(field, '=', value.strip())
            if 'company_id' in Model._fields:
                domain &= fields.Domain('company_id', 'in', [False, store.company_id.id])
            if 'store_id' in Model._fields:
                domain &= fields.Domain('store_id', 'in', [False, store.id])
            if 'store_ids' in Model._fields:
                domain &= fields.Domain('store_ids', 'in', [False, store.id])
            records = Model.search(domain, limit=2)
            records.check_access('read')
            options[model] = [{'branch_id': row.id, 'name': row.display_name,
                               'code': row.code if 'code' in row._fields else False}
                              for row in records]
        return {**self._identity(store, db_serial), 'contract_version': 2, 'options': options}

    @api.model
    @api.readonly
    @api_request
    def lookup_customer_v2(self, db_serial, code=False, phone=False, *, store_code=None):
        store = self._native_store()
        if bool(code) == bool(phone):
            raise UserError(_('A stable customer reference is required.'))
        if code and (not isinstance(code, str) or not code.strip()):
            raise UserError(_('A stable customer reference is required.'))
        if phone and (not isinstance(phone, str) or not phone.strip()):
            raise UserError(_('A stable customer reference is required.'))
        domain = fields.Domain('code', '=', code.strip()) if code else (
            fields.Domain('mobile_phone', '=', phone.strip())
            | fields.Domain('work_phone', '=', phone.strip())
            | fields.Domain('delivery_phone', '=', phone.strip()))
        domain &= (fields.Domain('default_store_id', '=', False)
                   | fields.Domain('default_store_id', '=', store.id))
        matches = self.env['ab_customer'].with_context(active_test=False).search(domain, limit=2)
        if len(matches) > 1 or (matches and not matches.active):
            raise UserError(_('The customer is missing or ambiguous on this branch.'))
        matches.check_access('read')
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'customer': {'branch_customer_id': matches.id, 'code': matches.code,
                             'name': matches.name, 'phone': matches.mobile_phone or matches.work_phone or matches.delivery_phone or '',
                             'address': matches.address or ''} if matches else False}

    @api.model
    @api_request
    def ensure_customer_v2(self, db_serial, token, customer, *, store_code=None):
        store = self._native_store(write=True)
        if not isinstance(customer, dict) or not isinstance(token, str) or not 16 <= len(token) <= 128:
            raise UserError(_('Invalid customer request.'))
        if (set(customer) != {'name', 'phone', 'address'}
                or any(not isinstance(customer[key], str) for key in customer)
                or not customer['name'].strip() or not customer['phone'].strip()):
            raise UserError(_('Invalid customer request.'))
        code = 'CC' + hashlib.sha256(token.encode()).hexdigest()[:14].upper()
        self._lock_operation('customer-registration:' + store.code)
        self._retain_operation_locks()
        Customer = self.env['ab_customer']
        Customer.check_access('create')
        matches = Customer.with_context(active_test=False).search(fields.Domain('code', '=', code), limit=2)
        if matches:
            if len(matches) != 1 or not matches.active or (
                matches.name != customer['name'] or matches.mobile_phone != customer['phone']
                or (matches.address or '') != (customer['address'] or '')
                or (matches.default_store_id and matches.default_store_id != store)
            ):
                raise UserError(_('The customer request token was already used with different data.'))
            record = matches
        else:
            record = Customer.create({'code': code, 'name': customer['name'],
                                      'mobile_phone': customer['phone'], 'address': customer['address'],
                                      'default_store_id': store.id})
        return {**self._identity(store, db_serial), 'contract_version': 2,
                'branch_customer_id': record.id, 'code': record.code}

    def _import_central_customer(self, central_id, code, phone, store):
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
        rows = connection.execute_kw('ab_customer', 'read', [[central_id]], {
            'fields': ['id', 'code', 'active', 'default_store_id', 'mobile_phone', 'work_phone', 'delivery_phone'],
            'context': {'active_test': False},
        })
        if len(rows) != 1 or rows[0].get('id') != central_id or rows[0].get('code') != code:
            raise UserError(_('Central customer reference changed.'))
        source = rows[0]
        assigned_store = source.get('default_store_id')
        if (not source.get('active') or (assigned_store and assigned_store[0] != store.id)
                or phone not in {source.get('mobile_phone'), source.get('work_phone'), source.get('delivery_phone')}):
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
                    or phone not in {imported.mobile_phone, imported.work_phone, imported.delivery_phone}
                    or (imported.default_store_id and imported.default_store_id != store)):
                raise UserError(_('Central customer import could not be verified.'))
            if cursor:
                cursor.write(previous)
            else:
                Cursor.search(fields.Domain('model_name', '=', 'ab_customer')).unlink()
        return imported

    @api.model
    @api_request
    def register_customer_v2(self, db_serial, token, customer, *, store_code=None):
        store = self._native_store()
        if not (self.env.user.has_group('ab_sales.group_call_center')
                or self.env.user.has_group('ab_sales.group_sales_stock_operator')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Branch API access is required.'))
        self.env['ab_customer'].check_access('read')
        if (not isinstance(token, str) or not 16 <= len(token) <= 128
                or not isinstance(customer, dict) or set(customer) != {'name', 'phone', 'address'}):
            raise UserError(_('Invalid customer request.'))
        details = self.env['ab_sales_pos_api']._validate_new_customer_payload(**customer)
        operation = self._operation(store, token, 'customer')
        self._retain_operation_locks()
        if operation.request_payload and operation.request_payload != details:
            raise UserError(_('The customer request token was already used with different data.'))
        if not operation.request_payload:
            operation.request_payload = details
        prior = operation.result or {}
        if prior.get('branch_customer_id') and prior.get('code'):
            imported = self.env['ab_customer'].browse(prior['branch_customer_id']).exists()
            if (imported and imported.active and imported.code == prior['code']
                    and details['phone'] in {imported.mobile_phone, imported.work_phone, imported.delivery_phone}
                    and (not imported.default_store_id or imported.default_store_id == store)):
                return prior
        try:
            result = self.env['ab_sales_inventory']._sales_stock_rpc(
                'register_customer', store=store.code, **details,
            )
        except requests.RequestException as error:
            if isinstance(error, requests.HTTPError) and error.response is not None:
                if error.response.status_code == 401:
                    raise UserError(_('Central authentication failed. Check the Branch Central database and API key.')) from error
                if error.response.status_code == 403:
                    raise UserError(_('Central denied customer registration. Check Branch enrollment and API user permissions.')) from error
            if not central_unreachable(error):
                raise UserError(_('Central rejected the customer registration request.')) from error
            return {**self._identity(store, db_serial), 'contract_version': 2,
                    'status': 'central_unavailable'}
        if result.get('status') == 'conflict':
            raise UserError(_('Central has archived or multiple customers with this phone number. Ask an administrator to review them.'))
        central_id, code = result.get('id'), result.get('code')
        if (result.get('status') not in ('created', 'found') or type(central_id) is not int
                or central_id <= 0 or not isinstance(code, str) or not code):
            raise UserError(_('Central returned an invalid customer registration response.'))
        imported = self._import_central_customer(central_id, code, details['phone'], store)
        response = {**self._identity(store, db_serial), 'contract_version': 2,
                    'status': result['status'], 'central_customer_id': central_id,
                    'branch_customer_id': imported.id, 'code': imported.code}
        operation.write({'state': 'done', 'result': response})
        return response

    @api.model
    @api.readonly
    @api_request
    def get_document_statuses_v2(self, db_serial, tokens, *, store_code=None):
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

    def _native_choice(self, model, branch_id):
        if not branch_id:
            return self.env[model]
        if type(branch_id) is not int or branch_id <= 0 or model not in self.env.registry:
            raise UserError(_('Invalid branch sale option.'))
        record = self.env[model].browse(branch_id).exists()
        record.check_access('read')
        if not record or ('active' in record._fields and not record.active):
            raise UserError(_('Invalid branch sale option.'))
        store = request_store(self)
        if (('company_id' in record._fields and record.company_id
             and record.company_id != store.company_id)
                or ('store_id' in record._fields and record.store_id
                    and record.store_id != store)
                or ('store_ids' in record._fields and record.store_ids
                    and store not in record.store_ids)):
            raise UserError(_('Invalid branch sale option.'))
        return record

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
        if set(source) - allowed or set(payload['choices']) - {'contract_id', 'doctor_id', 'promotion_id', 'sales_channel_id'}:
            raise UserError(_('Unsupported native sale field.'))
        customer = self._native_customer(payload['customer'])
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
                             ('sales_channel_id', 'ab_sales_channel')):
            if payload['choices'].get(field):
                if field not in self.env['ab_sales_header']._fields:
                    raise UserError(_('Branch module does not support field: %s') % field)
                values[field] = self._native_choice(model, payload['choices'][field]).id
        return values

    def _native_sale_lines(self, payload, header):
        sources = payload['lines']
        if not isinstance(sources, list) or not sources or len(sources) > 200:
            raise UserError(_('Provide sale lines for the branch request.'))
        codes = [row.get('product_code') for row in sources if isinstance(row, dict)]
        if len(codes) != len(sources) or any(not isinstance(code, str) or not code for code in codes):
            raise UserError(_('Invalid native sale line.'))
        products = self.env['ab_product'].search(fields.Domain('code', 'in', codes))
        if len(products) != len(set(codes)):
            raise UserError(_('A product code is missing or ambiguous on this branch.'))
        products.check_access('read')
        by_code = {product.code: product for product in products}
        payloads = self.env['ab_sales_inventory']._sales_stock_payloads(header.store_id, products)
        values = []
        for source in sources:
            if set(source) - {'product_code', 'uom_factor', 'qty_str', 'sell_price',
                              'target_sell_price', 'unavailable_reason', 'unavailable_reason_other',
                              'is_doctor_prescription_product'}:
                raise UserError(_('Unsupported native sale line field.'))
            product = by_code[source['product_code']]
            factor = source.get('uom_factor')
            if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            units = self.env['ab_product_uom'].search(
                fields.Domain('category_id', '=', product.uom_category_id.id)
                & fields.Domain('factor', '=', factor), limit=2,
            )
            if len(units) != 1 or (product.only_default_sales_uom and units != product.uom_id):
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            price = source.get('sell_price')
            if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
                raise UserError(_('Invalid native sale price.'))
            if not isinstance(source.get('qty_str'), str) or not source['qty_str'].strip():
                raise UserError(_('Invalid native sale quantity.'))
            values.append({**{key: value for key, value in source.items() if key in self.env['ab_sales_line']._fields},
                           'header_id': header.id, 'product_id': product.id, 'uom_id': units.id,
                           'inventory_json': payloads[product.id]})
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
        header._write_sale_metadata({'callcenter_operator': payload['employee'], **audit})
        self.env['ab_sales_line'].create(self._native_sale_lines(payload, header))
        if values.get('contract_id'):
            header._ab_contract_validate()
            header._ab_contract_validate_store_allowed(check_status=False)
        program_id = payload['choices'].get('promotion_id')
        if program_id:
            if 'applied_program_ids' not in header._fields:
                raise UserError(_('Branch promotions are unavailable.'))
            program = self._native_choice('ab_promo_program', program_id)
            header.applied_program_ids = [fields.Command.set(program.ids)]
            header.btn_apply_promotion()
            if program not in header.applied_program_ids:
                raise UserError(_('The branch promotion is not eligible for this sale.'))
        return header

    @api.model
    @api_request
    def submit_stock_sale(self, db_serial, token, payload, request_revision=1, *, store_code=None):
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
        issued, previous = Return._sales_return_batch_evidence(sale)
        batches_by_line = Return._sales_return_batches_by_line(issued, sale)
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
                     issued[(line.id, source.id)] * Decimal(str(source.sales_reference_per_piece))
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
            lines.append({'branch_sale_line_id': line.id, 'product_code': facts['product'],
                          'unit_factor': factor, 'unit': facts['unit'], 'price': facts['price'],
                          'remaining_qty': ui._remaining_source_qty(line, factor, returned[line.id]),
                          'qty_sold': line.qty, 'batches': batches})
        return {**self._identity(sale.store_id, db_serial), 'contract_version': 2,
                'branch_sale_id': sale.id, 'lines': lines}

    @api.model
    @api.readonly
    @api_request
    def prepare_stock_return(self, db_serial, branch_sale_id, *, store_code=None):
        store = self._native_store(kind='return')
        sale = self._native_original_sale(store, branch_sale_id)
        return self._native_return_preview(sale, db_serial)

    @api.model
    @api_request
    def submit_stock_return(self, db_serial, branch_sale_id, token, lines, employee,
                            notes='', request_revision=1, *, store_code=None):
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
                units = self.env['ab_product_uom'].search(
                    fields.Domain('category_id', 'in', sale.line_ids.product_id.uom_category_id.ids))
                originals = {line.id: line for line in sale.line_ids}
                rows = []
                for row in lines:
                    if (not isinstance(row, dict) or set(row) != {
                            'branch_sale_line_id', 'branch_batch_source_id', 'qty', 'unit_factor'}
                            or type(row['branch_sale_line_id']) is not int
                            or type(row['branch_batch_source_id']) is not int
                            or row['branch_batch_source_id'] < 0
                            or type(row['unit_factor']) not in (int, float)):
                        raise UserError(_('Invalid native return line.'))
                    line = originals.get(row['branch_sale_line_id'])
                    matching = units.filtered(lambda unit: line and unit.category_id == line.product_id.uom_category_id
                                              and unit.factor == row['unit_factor'])
                    if len(matching) != 1:
                        raise UserError(_('Branch product unit is missing or ambiguous.'))
                    rows.append({'line_id': line.id, 'uom_id': matching.id, 'qty': row['qty'],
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
    def get_sales_day_v2(self, db_serial, sale_date, after=0, *, store_code=None):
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
        for line in records[:500].sudo():
            facts = line.stock_evidence_json
            if not facts or not facts.get('product') or not facts.get('factor'):
                raise ValidationError(_('The original sale has no verified stock history.'))
            rows.append({'branch_line_id': line.id, 'product_code': facts['product'],
                         'quantity': line.qty * facts['factor']})
        return {**self._identity(store, db_serial), 'contract_version': 2, 'sale_date': str(day),
                'data': rows, 'next_after': rows[-1]['branch_line_id'] if len(records) > 500 else False}
