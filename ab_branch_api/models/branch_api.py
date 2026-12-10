"""Versioned branch boundary. Only the branch executes E-Plus business writes."""
from contextvars import ContextVar
import hashlib
import json
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools import config

from .routing import api_request, request_store, STORE_UNSET, _ODOO_READ_METHODS


SOURCE_UNSET = object()

_return_employee = ContextVar('branch_api_return_employee', default=None)
FORCE_ID_SALE_MODELS = frozenset({
    'ab_product', 'ab_contract', 'ab_hr_employee', 'ab_doctor', 'ab_promo_program',
})


class BranchApiOperation(models.Model):
    _name = 'ab_branch_api_operation'
    _description = 'Branch API Operation'
    _rec_name = 'token'
    _order = 'id desc'

    active = fields.Boolean(default=True)
    token = fields.Char(required=True, index=True)
    user_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    kind = fields.Selection([('sale', 'Sale'), ('return', 'Return')], required=True)
    state = fields.Selection([
        ('draft', 'Draft'), ('processing', 'Processing'), ('done', 'Done'),
        ('uncertain', 'Needs Reconciliation'), ('retryable', 'Ready to Retry'),
        ('rejected', 'Rejected'),
    ], default='draft', required=True)
    sale_guard_version = fields.Integer(readonly=True, copy=False)
    sale_prepared_revision = fields.Integer(readonly=True, copy=False)
    request_revision = fields.Integer(default=1, readonly=True, copy=False)
    request_payload = fields.Json(readonly=True, copy=False)
    attempt_history = fields.Json(readonly=True, copy=False)
    recovery_enabled = fields.Boolean(readonly=True)
    commit_evidence = fields.Json(readonly=True)
    payload_hash = fields.Char(readonly=True)
    reservation_key = fields.Char(readonly=True, index=True)
    _unique_reservation = models.Constraint('UNIQUE(reservation_key)', 'Another return for this invoice needs completion or reconciliation.')
    record_id = fields.Integer(readonly=True)
    result = fields.Json(readonly=True)
    message = fields.Text(readonly=True)
    _unique_token = models.Constraint('UNIQUE(token)', 'Request token already exists.')


class BranchApi(models.AbstractModel):
    _name = 'ab_branch_api'
    _description = 'Branch API'

    @api.model
    def _authenticate_replica(self, db_serial):
        self._authenticate_bearer()
        if type(db_serial) is not int or db_serial <= 0:
            raise UserError(_('DB serial must be a positive integer.'))
        try:
            configured_serial = int(config.get('db_serial', 0) or 0)
        except (TypeError, ValueError):
            configured_serial = 0
        if db_serial != configured_serial:
            raise AccessError(_('DB serial does not match this branch server.'))
        replica = self.env['ab_replica_db'].sudo().search(
            fields.Domain('db_serial', '=', db_serial) & fields.Domain('active', '=', True), limit=2)
        if len(replica) != 1:
            raise UserError(_('An active replica is required for this DB serial.'))
        return replica

    @api.model
    def _resolve_store(self, replica, store_eplus_serial=STORE_UNSET, required=True):
        if store_eplus_serial is STORE_UNSET:
            default = replica.default_sales_store_id
            if not default:
                if required:
                    raise UserError(_('Select a store or configure a default sales store for this operation.'))
                return self.env['ab_store']
            store = default.sudo().filtered(lambda record: record.active and record.allow_sale)
        else:
            if type(store_eplus_serial) is not int or store_eplus_serial <= 0:
                raise UserError(_('The external store reference must be a positive integer.'))
            store = self.env['ab_store'].sudo().search(
                fields.Domain('eplus_serial', '=', store_eplus_serial)
                & fields.Domain('active', '=', True) & fields.Domain('allow_sale', '=', True), limit=2)
        if len(store) != 1:
            raise UserError(_('An unambiguous active sales store is required for this external reference.'))
        if store not in replica.allowed_sales_store_ids or store.company_id not in self.env.companies:
            raise AccessError(_('The selected store is not in the replica Allowed Sales Stores.'))
        # Metadata lookup is privileged; business records retain the caller's environment.
        store = self.env['ab_store'].browse(store.id)
        store.check_access('read')
        return store

    @api.model
    def _resolve_store_code(self, replica, store_code):
        if not isinstance(store_code, str) or not store_code.strip():
            raise UserError(_('A store code is required for this branch request.'))
        stores = self.env['ab_store'].sudo().search(
            fields.Domain('code', '=', store_code.strip())
            & fields.Domain('active', '=', True)
            & fields.Domain('allow_sale', '=', True), limit=2,
        )
        if len(stores) != 1:
            raise UserError(_('A unique active sales store is required for this code.'))
        store = stores[0]
        if store not in replica.allowed_sales_store_ids or store.company_id not in self.env.companies:
            raise AccessError(_('The selected store is not in the replica Allowed Sales Stores.'))
        store = self.env['ab_store'].browse(store.id)
        store.check_access('read')
        return store

    @api.model
    def _business_permissions(self, kind, post=False, raise_exception=True):
        names = ['ab_sales_header', 'ab_sales_line', 'ab_product', 'ab_product_uom']
        if kind == 'return':
            names += ['ab_sales_return_header', 'ab_sales_return_line']
        for name in names:
            operations = ['read']
            if post and name in (('ab_sales_return_header', 'ab_sales_return_line')
                                 if kind == 'return' else ('ab_sales_header', 'ab_sales_line')):
                operations += ['create', 'write']
            for operation in operations:
                model = self.env[name]
                if raise_exception:
                    model.check_access(operation)
                elif not model.has_access(operation):
                    return False
        return True

    @api.model
    @api_request
    def get_capabilities(self, db_serial, *, store_eplus_serial=STORE_UNSET, store_code=None):
        store = request_store(self, required=False)
        self._business_permissions('sale')
        native = store_code is not None
        methods = _ODOO_READ_METHODS
        if native:
            from .routing import _NATIVE_V2_METHODS
            methods = methods | _NATIVE_V2_METHODS
        stock_ready = can_post = False
        if native:
            self._native_store()
            try:
                stock_ready = self._native_stock_ready(store)
                self.env['ab_sales_inventory']._sales_stock_operator(store)
                can_post = (stock_ready and store.sudo().callcenter_native_write_enabled
                            and self._business_permissions('sale', post=True, raise_exception=False))
            except (AccessError, UserError):
                pass
        return {'version': 2 if native else 1, 'sales_submission_guard': 2 if native else 0,
                'native_write_enabled': bool(native and store.sudo().callcenter_native_write_enabled),
                'submission_source_identity': 0,
                'delivery_notifications': int('ab_delivery_request' in self.env.registry),
                **self._identity(store, db_serial),
                 'store_name': store.display_name or '', 'branch_store_id': store.id,
                 'stock_ready': stock_ready, 'can_post': bool(can_post),
                 'methods': sorted(methods)}

    @api.model
    def _identity(self, store, db_serial):
        return {'db_serial': db_serial, 'store_code': store.code if store else False,
                'store_eplus_serial': int(store.eplus_serial) if store else False}

    @api.model
    def _resolve(self, model, ref):
        if not isinstance(ref, dict) or len(ref) != 1:
            raise UserError(_('A stable record reference is required.'))
        key, value = next(iter(ref.items()))
        if key == 'xmlid':
            records = self.env[model].search(fields.Domain('id', 'in',
                self.env['ir.model.data'].sudo().search(
                    fields.Domain('module', '=', str(value).split('.', 1)[0])
                    & fields.Domain('name', '=', str(value).split('.', 1)[-1])
                    & fields.Domain('model', '=', model)).mapped('res_id')), limit=2)
        elif key == 'id' and model in FORCE_ID_SALE_MODELS:
            if type(value) is not int or value <= 0:
                raise UserError(_('Unsupported record reference.'))
            records = self.env[model].search(fields.Domain('id', '=', value), limit=2)
        elif model == 'ab_hr_employee' and key == 'costcenter_code':
            records = self.env[model].search(fields.Domain('costcenter_id.code', '=', str(value)), limit=2)
        elif key in ('eplus_serial', 'code') and key in self.env[model]._fields:
            records = self.env[model].search(fields.Domain(key, '=', value), limit=2)
        else:
            raise UserError(_('Unsupported record reference.'))
        if len(records) != 1:
            if model == 'ab_customer':
                raise UserError(_('The selected customer is missing, inactive or duplicated on this branch. Synchronize customers or select another customer.'))
            if model == 'ab_contract':
                raise UserError(_('The selected contract is missing, inactive or duplicated on this branch. Synchronize contracts or select another contract.'))
            raise UserError(_('Branch reference is missing or ambiguous: %s') % model)
        records.check_access('read')
        if key == 'id' and not records.active:
            raise UserError(_('Branch reference is missing or ambiguous: %s') % model)
        return records

    @api.model
    @api_request
    def search_products(self, db_serial, query='', limit=60, offset=0, *, store_eplus_serial=STORE_UNSET):
        self._business_permissions('sale')
        domain = fields.Domain('active', '=', True)
        if query:
            domain &= fields.Domain('name', 'ilike', str(query)[:120]) | fields.Domain('code', 'ilike', str(query)[:120])
        products = self.env['ab_product'].search(domain, limit=min(max(int(limit), 1), 120),
                                                  offset=max(int(offset), 0), order='name, id')
        return [{'product_serial': int(p.eplus_serial or 0), 'code': p.code or '',
                 'name': p.display_name} for p in products if p.eplus_serial]

    @api.model
    @api_request
    def get_stock_lines(self, db_serial, product_serials, *, store_eplus_serial=STORE_UNSET):
        store = request_store(self)
        self._business_permissions('sale')
        return self._stock_lines(store, db_serial, product_serials)

    @api.model
    def _stock_lines(self, store, db_serial, product_serials):
        serials = sorted({int(s) for s in product_serials if int(s) > 0})
        if len(serials) > 200:
            raise UserError(_('At most 200 products may be requested.'))
        if not serials:
            return {**self._identity(store, db_serial), 'data': []}
        products = self.env['ab_product'].search(fields.Domain('eplus_serial', 'in', serials))
        if set(products.mapped('eplus_serial')) != set(serials):
            raise AccessError(_('Requested products are not accessible.'))
        rows = self.env['ab_sales_header']._backend_stock_lines(store, serials)
        return {**self._identity(store, db_serial),
                'data': [dict(row, db_serial=db_serial) for row in rows]}

    @api.model
    def _operation(self, store, token, kind):
        if not isinstance(token, str) or not 16 <= len(token) <= 128:
            raise UserError(_('A request token between 16 and 128 characters is required.'))
        self._lock_operation(token)
        Operation = self.env['ab_branch_api_operation'].sudo()
        operation = Operation.search(fields.Domain('token', '=', token), limit=1)
        if not operation:
            # A unique constraint arbitrates concurrent first submissions; a retry sees the winner.
            operation = Operation.create({'user_id': self.env.uid, 'store_id': store.id,
                                          'token': token, 'kind': kind})
        if operation.user_id.id != self.env.uid or operation.store_id != store or operation.kind != kind:
            raise AccessError(_('Request token belongs to another operation.'))
        return operation

    @api.model
    @api_request
    def get_operation_status(self, db_serial, token, *, store_eplus_serial=STORE_UNSET):
        store = request_store(self)
        self._business_permissions('sale')
        operation = self.env['ab_branch_api_operation'].sudo().search(
            fields.Domain('user_id', '=', self.env.uid) & fields.Domain('token', '=', token)
            & fields.Domain('store_id', '=', store.id), limit=1)
        if not operation:
            return {**self._identity(store, db_serial), 'state': 'not_found', 'token': token, 'request_revision': 0}
        self._business_permissions(operation.kind)
        if operation.record_id:
            if operation.kind in ('sale', 'return'):
                model = 'ab_sales_header' if operation.kind == 'sale' else 'ab_sales_return_header'
                self.env[model].browse(operation.record_id).check_access('read')
        if operation.kind == 'sale' and operation.sale_guard_version == 1:
            result = self._guarded_sale_result(operation)
            return dict(result, state=operation.state, result=result)
        return {**self._identity(store, db_serial), 'state': operation.state,
                'result': ({**operation.result, **self._identity(store, db_serial)} if operation.result else {}),
                'message': operation.message or ''}

    @api.model
    def _assert_invoice_branch(self, store, invoice, require_saved=False):
        return self.env['ab_sales_return_header']._backend_invoice_date(store, invoice, require_saved)

    @api.model
    def _return_header(self, store, operation, invoice):
        if int(invoice) <= 0:
            raise AccessError(_('Return invoice does not match the request.'))
        header = self.env['ab_sales_return_header'].browse(operation.record_id).exists()
        if header:
            header.check_access('write')
            header.line_ids.check_access('write')
            if (header.store_id != store or header.origin_eplus_serial != int(invoice)
                    or not header.is_callcenter_order):
                raise AccessError(_('Return invoice does not match the request.'))
        else:
            self._assert_invoice_branch(store, invoice)
            sources = self.env['ab_sales_header'].search(fields.Domain('store_id', '=', store.id)
                & fields.Domain('eplus_serial', '=', int(invoice)), limit=2)
            if len(sources) != 1:
                raise UserError(_('A unique original sale is required for this return.'))
            header = self.env['ab_sales_return_header']._create_callcenter_order({
                'store_id': store.id, 'origin_header_id': sources.id})
            operation.record_id = header.id
        return header

    @api.model
    def _return_snapshot(self, header, db_serial):
        names = ['source_itm_unit', 'source_uom_factor', 'item_unit1_unit2', 'item_unit1_unit3',
                 'qty_sold_source', 'max_returnable_source', 'qty_sold', 'max_returnable_qty',
                 'sell_price', 'cost', 'itm_eplus_id', 'sth_id', 'sto_id', 'c_id', 'std_id', 'itm_nexist']
        lines = []
        for line in header.line_ids:
            values = {name: line[name] for name in names}
            values['uom_factor'] = float(line.uom_id.factor or line.source_uom_factor or 1)
            values['selected_qty_source'] = float(line._qty_to_source_unit())
            lines.append(values)
        return {**self._identity(header.store_id, db_serial), 'invoice': int(header.origin_eplus_serial),
                'branch_return_id': header.id, 'status': header.status,
                'sales_return_id': int(header.sales_return_id or 0),
                'f_transaction_id': int(header.f_transaction_id or 0),
                'total_sales_net': float(header.total_sales_net),
                'total_return_value': float(header.total_return_value), 'lines': lines}

    @api.model
    @api_request
    def get_return_invoice(self, db_serial, invoice, token, selections=False, *, store_eplus_serial=STORE_UNSET):
        store = request_store(self)
        self._business_permissions('return', post=True)
        operation = self._operation(store, token, 'return')
        if operation.state in ('processing', 'uncertain'):
            self._reconcile_post(operation)
        header = self._return_header(store, operation, invoice)
        if header.status != 'saved':
            self._assert_invoice_branch(store, invoice)
            header._backend_prepare()
            if selections is not False:
                self._apply_return_lines(header, selections)
        return self._return_snapshot(header, db_serial)

    @api.model
    def _run_post(self, operation, payload, callback, failure_snapshot=None):
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        if operation.payload_hash and operation.payload_hash != digest:
            raise UserError(_('The request token was already used with different data.'))
        if operation.state not in ('draft', 'retryable'):
            if operation.payload_hash != digest:
                raise UserError(_('The request token was already used with different data.'))
            if operation.state == 'done':
                return {**(operation.result or {}),
                        **self._identity(request_store(self), int(config.get('db_serial')))}
            raise UserError(_('Operation outcome needs reconciliation. Check the branch before retrying.'))
        operation.write({'state': 'processing', 'payload_hash': digest,
                         'recovery_enabled': operation.kind in ('sale', 'return'),
                         'commit_evidence': False})
        # Durably reserve before crossing the SQL Server/PostgreSQL transaction boundary.
        # Concurrent updates conflict under Odoo repeatable-read; no automatic external retry.
        self.env.cr.commit()
        try:
            result = callback()
        except Exception as error:
            partial = {}
            if failure_snapshot:
                try:
                    partial = failure_snapshot()
                except Exception:
                    pass
            self.env.cr.rollback()
            operation.invalidate_recordset()
            operation.write({'state': 'uncertain', 'message': str(error), 'result': partial})
            self.env.cr.commit()
            raise
        operation.write({'state': 'done', 'result': result, 'message': '', 'reservation_key': False})
        self.env.cr.commit()
        return result

    @api.model
    def _apply_return_lines(self, header, lines):
        header.check_access('write')
        header.line_ids.check_access('write')
        by_id = {int(line.std_id): line for line in header.line_ids}
        seen = set()
        header.line_ids.write({'qty_str': '0'})
        for selected in lines:
            source_id = int(selected['std_id'])
            qty = float(selected['qty_source'])
            if source_id in seen or source_id not in by_id or not math.isfinite(qty) or qty < 0:
                raise UserError(_('Invalid return line or quantity.'))
            seen.add(source_id)
            line = by_id[source_id]
            if int(selected['product_serial']) != line.itm_eplus_id:
                raise UserError(_('Return product does not match the original invoice line.'))
            factor = float(line.uom_id.factor or line.source_uom_factor or 1)
            line.qty_str = str(qty * float(line.source_uom_factor or 1) / factor)

    @api.model
    def _validate_return_employee(self, employee_ref):
        if not employee_ref:
            raise UserError(_('A return employee is required. Log in to the callcenter POS or select a return employee in the Administrator return form.'))
        try:
            employee = self.with_context(active_test=False)._resolve('ab_hr_employee', employee_ref)
        except UserError as error:
            raise UserError(_('The return employee is missing or ambiguous on this branch. Check the employee cost center code.')) from error
        employee.check_access('read')
        costcenter = employee.costcenter_id
        costcenter.check_access('read')
        if not employee.active or not costcenter or not costcenter.active:
            raise UserError(_('The return employee and employee cost center must be active on this branch.'))
        if costcenter.eplus_serial <= 0:
            raise UserError(_('The return employee has no external mapping on this branch. Configure the external reference on the employee cost center before retrying.'))
        return employee

    @api.model
    @api_request
    def submit_return(self, db_serial, invoice, token, lines, notes='', employee_ref=False, *, source_db_serial=SOURCE_UNSET, source_database_uuid=None, store_eplus_serial=STORE_UNSET):
        store = request_store(self)
        self._business_permissions('return', post=True)
        origin = {}
        if source_db_serial is not SOURCE_UNSET or source_database_uuid is not None:
            origin = self._validated_source_identity(source_db_serial, source_database_uuid)
        operation = self._operation(store, token, 'return')
        payload = {'invoice': int(invoice), 'lines': lines, 'notes': str(notes), 'employee_ref': employee_ref}
        if origin:
            payload.update(source_db_serial=source_db_serial, source_database_uuid=source_database_uuid)
        self._prepare_post(operation, payload)
        if operation.state == 'done':
            self._return_header(store, operation, invoice)
            return self._run_post(operation, payload, lambda: {})
        employee = self._validate_return_employee(employee_ref)
        header = self._return_header(store, operation, invoice)
        invoice_date = self._assert_invoice_branch(store, invoice, require_saved=True)
        header._validate_invoice_return_window(sth_id=int(invoice), sec_insert_date=invoice_date)
        if origin:
            header._write_sale_metadata(dict(header.sudo().metadata or {}, schema_version=1, **origin))
        header._backend_prepare()
        self._apply_return_lines(header, lines)
        header.notes = str(notes)
        header._validate_return()
        if not operation.payload_hash:
            operation.request_payload = payload
        operation.reservation_key = 'return:%s:%s' % (store.id, int(invoice))

        def post():
            actor_token = _return_employee.set(employee.id if employee else None)
            try:
                posted = header._backend_submit()
                if (not posted or header.status != 'saved'
                        or not header.sales_return_id or not header.f_transaction_id):
                    raise UserError(header.push_message or _(
                        'The branch could not record the posting identifiers. Retry using the same bill.'))
                return self._return_snapshot(header, db_serial)
            finally:
                _return_employee.reset(actor_token)
        return self._run_post(operation, payload, post, lambda: {
            **self._identity(store, db_serial),
            'branch_return_id': header.id, 'sales_return_id': int(header.sales_return_id or 0),
            'f_transaction_id': int(header.f_transaction_id or 0), 'status': header.status})

    @api.model
    @api_request
    def submit_sale(self, db_serial, token, payload, push_to_eplus=True, *, request_revision=1, store_eplus_serial=STORE_UNSET):
        return self._submit_guarded_sale(db_serial, token, payload, request_revision, push_to_eplus)

    def _prepare_sale_header(self, operation, payload, header=False):
        store = request_store(self)
        token = operation.token
        Pos = self.env['ab_sales_pos_api']
        header_model = self.env['ab_sales_header']
        allowed = {'customer_id', 'employee_id', 'employee_delivery_id', 'contract_id', 'doctor_id', 'sales_channel_id',
                   'is_delivery', 'delivery_notify', 'delivery_instructions',
                   'description', 'invoice_address', 'new_customer_name',
                   'new_customer_phone', 'new_customer_address', 'customer_insurance_name',
                   'customer_insurance_number', 'total_invoice_discount', 'is_doctor_prescription',
                   'bill_customer_name', 'bill_customer_phone', 'bill_customer_address',
                   'pos_hr_employee_id', 'pos_hr_device_uid', 'pos_hr_device_name', 'pos_hr_device_ip'}
        context = self._sale_metadata_context(payload)
        values, metadata = self._sale_values_with_metadata(
            header_model, payload.get('header', {}), allowed, context,
            context['header'] if context is not None else None)
        values.update({'store_id': store.id, 'pos_client_token': token, 'status': 'prepending'})
        draft = header_model.new(values)
        draft._validate_new_customer()
        if values.get('contract_id'):
            draft._ab_contract_validate()
            draft._ab_contract_validate_store_allowed(check_status=False)
        if values.get('customer_id'):
            customer = self.env['ab_customer'].browse(values['customer_id'])
            if not customer.eplus_serial:
                raise UserError(_('The selected customer has no external reference. Synchronize customers before submitting.'))
        if header:
            header.check_access('write')
            header.line_ids.check_access('write')
            header.line_ids.unlink()
            values.pop('pos_client_token')
            values.pop('status')
            if self._uses_central_inventory(store):
                values.pop('store_id', None)
            header.write(values)
            if 'applied_program_ids' in header._fields:
                header.applied_program_ids = [fields.Command.clear()]
        else:
            header = header_model._create_callcenter_order(values)
            operation.record_id = header.id
        Line = self.env['ab_sales_line']
        origin = self._sale_source_identity(payload)
        if origin:
            metadata = dict(metadata or {'relation_models': {}, 'values': {}}, schema_version=1, **origin)
            if payload.get('promotion'):
                metadata['source_promotion_id'] = self._resolve('ab_promo_program', payload['promotion']).id
        header._write_sale_metadata(metadata)
        line_values, line_metadata = [], []
        for index, source in enumerate(payload.get('lines', [])):
            if not isinstance(source, dict):
                raise UserError(_('Invalid sale payload.'))
            line_source = {key: value for key, value in source.items() if key != 'uom_factor'}
            vals, metadata = self._sale_values_with_metadata(Line, line_source, {'product_id', 'qty_str', 'sell_price',
                'unavailable_reason', 'unavailable_reason_other', 'target_sell_price', 'is_doctor_prescription_product'},
                context, context['lines'][index] if context is not None else None)
            line_metadata.append(metadata)
            product = self.env['ab_product'].browse(vals.get('product_id')).exists()
            if not product:
                raise UserError(_('Product is required.'))
            try:
                factor = float(source.get('uom_factor', product.uom_id.factor))
            except (TypeError, ValueError):
                raise UserError(_('Branch product unit is missing or ambiguous.')) from None
            if not math.isfinite(factor) or factor <= 0:
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            uom = self.env['ab_product_uom'].search(fields.Domain('category_id', '=', product.uom_category_id.id)
                                                   & fields.Domain('factor', '=', factor), limit=2)
            if len(uom) != 1 or (product.only_default_sales_uom and uom != product.uom_id):
                raise UserError(_('Branch product unit is missing or ambiguous.'))
            vals.update({'uom_id': Pos._pos_line_uom_id(product, uom.id), 'header_id': header.id})
            Pos._pos_fill_inventory_json_for_price_validation(header, vals)
            line_values.append(vals)
        lines = Line.create(line_values)
        for line, metadata in zip(lines, line_metadata):
            line._write_sale_metadata(metadata)
        if payload.get('promotion'):
            program = self._resolve('ab_promo_program', payload['promotion'])
            header.applied_program_ids = [fields.Command.set(program.ids)]
            header.btn_apply_promotion()
            if program not in header.applied_program_ids:
                raise UserError(_('Promotion %(promotion)s is not eligible: source %(source)s, destination %(destination)s.') % {
                    'promotion': program.display_name, 'source': origin.get('source_db_serial', config.get('db_serial')),
                    'destination': config.get('db_serial')})
        Pos._fill_lines_balance_from_offline(header)
        return header

    @api.model
    def _sale_values(self, model, source, allowed):
        values, _metadata = self._sale_values_with_metadata(model, source, allowed)
        return values


class BranchSaleAndReturnEmployee(models.Model):
    _inherit = 'ab_sales_header'

    @api.model
    def _get_eplus_emp_id(self, employee=False):
        actor = _return_employee.get()
        if not employee and actor:
            employee = self.env['ab_hr_employee'].browse(actor)
        return super()._get_eplus_emp_id(employee=employee)

    @api.model
    def _get_employee_delivery_id(self, employee=False):
        delivery_id = super()._get_employee_delivery_id(employee=employee)
        if delivery_id or employee or not self:
            return delivery_id
        self.ensure_one()
        if not self.is_callcenter_order or not self.is_delivery:
            return delivery_id
        # Callcenter users do not select branch delivery staff. E-Plus still
        # requires a delivery representative, so use the same branch employee
        # already validated by the normal sale posting workflow.
        sales_employee = self.employee_id
        if 'pos_hr_employee_id' in self._fields and self.pos_hr_employee_id:
            sales_employee = self.pos_hr_employee_id
        return self._get_eplus_emp_id(employee=sales_employee) or None
