"""Callcenter adapters for the versioned ab_branch_api provider."""
import math
from contextlib import contextmanager
from uuid import NAMESPACE_URL, uuid4, uuid5
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .ab_sales_branch_rpc_config import BranchBeforeDispatch, STATUS_POLL_TIMEOUT


_CC_RETURN_WORKFLOW = object()


class BranchClient(models.AbstractModel):
    _name = 'ab_sales_branch_client'
    _description = 'Sales Branch API Client'


    @api.model
    def _config(self, store):
        store = store.exists()
        store.check_access('read')
        if not store or not store.code:
            raise UserError(_('A store code is required.'))
        allowed = self.env['ab_sales_header']._get_allowed_store_ids()
        if store.id not in allowed:
            raise AccessError(_('This store is not allowed.'))
        config = self.env['ab_sales_branch_rpc_config'].sudo().search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('active', '=', True), limit=1)
        if not config:
            raise UserError(_('No active branch RPC configuration was found for the selected store.'))
        return config

    @api.model
    def _stock(self, store, products):
        products.check_access('read')
        local_factors = {product.code: product.uom_id.factor for product in products if product.code}
        if len(local_factors) != len(products) or any(factor <= 0 for factor in local_factors.values()):
            raise UserError(_('Invalid product unit.'))
        codes = sorted(local_factors)
        config = self._config(store)
        rows = []
        for offset in range(0, len(codes), 200):
            batch = codes[offset:offset + 200]
            response = config._native_call('get_stock_snapshot_v2', product_codes=batch)
            if not isinstance(response.get('data'), list):
                raise UserError(_('The branch returned invalid stock data.'))
            seen = set()
            for product in response['data']:
                code = product.get('product_code')
                if code not in batch or code in seen or not isinstance(product.get('batches'), list):
                    raise UserError(_('The branch returned invalid stock data.'))
                seen.add(code)
                factor = product.get('unit_factor')
                if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
                    raise UserError(_('The branch returned invalid stock data.'))
                ratio = factor / local_factors[code]
                for item in product['batches']:
                    qty, price = item.get('qty'), item.get('price')
                    if (type(qty) not in (int, float) or type(price) not in (int, float)
                            or not math.isfinite(qty) or not math.isfinite(price)
                            or qty < 0 or price < 0):
                        raise UserError(_('The branch returned invalid stock data.'))
                    rows.append({'product_code': code, 'source_id': item.get('branch_batch_id'),
                                 'qty': qty * ratio, 'qty_in_small_unit': qty * factor, 'price': price / ratio,
                                 'cost': 0.0, 'exp_date': item.get('expires_on')})
            if seen != set(batch):
                raise UserError(_('The branch returned incomplete stock data.'))
        return rows

    @api.model
    def _sale_relation_ids(self, field, value, allow_inactive=False):
        """Normalize a new submission snapshot without executing ORM commands."""
        error = _('Invalid source relation for branch submission.')
        if field.type == 'many2one':
            if isinstance(value, (list, tuple)):
                value = value[0] if value else False
            ids = [value] if value else []
        elif not value:
            ids = []
        elif isinstance(value, (list, tuple)) and all(type(item) is int for item in value):
            ids = list(value)
        else:
            ids = []
            # Snapshot starts empty. Creation, updates and deletion are never allowed.
            for command in value if isinstance(value, (list, tuple)) else [None]:
                if not isinstance(command, (list, tuple)) or len(command) != 3:
                    raise UserError(error)
                op, record_id, data = command
                if type(op) is not int:
                    raise UserError(error)
                if op == 6 and record_id == 0 and isinstance(data, (list, tuple)):
                    ids = list(data)
                elif op == 5 and record_id == 0 and data == 0:
                    ids = []
                elif op in (3, 4) and type(record_id) is int and record_id > 0 and data == 0:
                    ids = [i for i in ids if i != record_id]
                    if op == 4:
                        ids.append(record_id)
                else:
                    raise UserError(error)
        if any(type(item) is not int or item <= 0 for item in ids):
            raise UserError(error)
        ids = list(dict.fromkeys(ids))
        records = self.env[field.comodel_name].browse(ids).exists()
        if len(records) != len(ids):
            raise UserError(error)
        records.check_access('read')
        if not allow_inactive and 'active' in records._fields and any(not record.active for record in records):
            raise UserError(error)
        return ids

    @api.model
    def _sale_customer_reference(self, customer):
        customer.check_access('read')
        if not customer.code:
            raise UserError(_('A stable customer code is required.'))
        return {'code': customer.code}

    def _employee_reference(self, employee):
        employee.check_access('read')
        if not employee or not employee.active:
            raise UserError(_('A valid sales employee is required.'))
        result = {'operator': f'{self.env.cr.dbname}:{employee.id}:{employee.display_name}'[:250]}
        if employee.accid:
            result['accid'] = str(employee.accid)
        if employee.costcenter_id.code:
            result['costcenter_code'] = str(employee.costcenter_id.code)
        return result

    @api.model
    def _sale_correction_payload(self, wire):
        """Extension point for a copied wire payload in a confirmed rejected revision."""
        return wire

    @api.model
    def _sale_payload(self, payload):
        pos = self.env['ab_sales_pos_api']
        values = pos._pos_submission_header_vals(payload)
        store = self.env['ab_store'].browse(int(values.get('store_id') or 0)).exists()
        config = self._config(store)
        token = str((payload.get('header') or {}).get('pos_client_token') or '').strip()
        if not token:
            raise UserError(_('A sale request token is required.'))
        header = {}
        for name in ('is_delivery', 'description', 'invoice_address', 'bill_customer_name',
                     'bill_customer_phone', 'bill_customer_address', 'total_invoice_discount',
                     'customer_insurance_name', 'customer_insurance_number', 'is_doctor_prescription',
                     'delivery_notify', 'delivery_instructions'):
            if name in values:
                header[name] = values[name]
        customer_ref = False
        customer = self.env['ab_customer'].browse(int(values.get('customer_id') or 0)).exists()
        if customer:
            customer.check_access('read')
            if not customer.code:
                raise UserError(_('A stable customer code is required.'))
            found = config._native_call('lookup_customer_v2', code=customer.code)
            if found['customer']:
                customer_ref = {'branch_customer_id': found['customer']['branch_customer_id']}
            else:
                identity = str(uuid5(NAMESPACE_URL, 'branch-customer/%s/%s/%s' % (
                    self.env.cr.dbname, store.code, customer.code)))
                created = config._native_call('ensure_customer_v2', token=identity, customer={
                    'name': customer.name, 'phone': customer.mobile_phone or '',
                    'address': customer.address or ''})
                customer_ref = {'branch_customer_id': created['branch_customer_id']}
        elif values.get('new_customer_name'):
            identity = str(uuid5(NAMESPACE_URL, 'branch-new-customer/%s/%s' % (
                self.env.cr.dbname, token)))
            created = config._native_call('ensure_customer_v2', token=identity, customer={
                'name': values['new_customer_name'], 'phone': values.get('new_customer_phone') or '',
                'address': values.get('new_customer_address') or ''})
            customer_ref = {'branch_customer_id': created['branch_customer_id']}
        employee_id = values.get('pos_hr_employee_id') or values.get('employee_id')
        if isinstance(employee_id, (list, tuple)):
            employee_id = employee_id[0] if employee_id else False
        employee = self.env['ab_hr_employee'].browse(int(employee_id or 0)).exists()
        employee_ref = self._employee_reference(employee)
        requested = {}
        selected = {}
        option_names = {'contract_id': _('contract'), 'doctor_id': _('doctor'),
                        'promotion_id': _('promotion')}
        for field, model_name in (('contract_id', 'ab_contract'), ('doctor_id', 'ab_doctor'),
                                  ('promotion_id', 'ab_promo_program')):
            local_id = payload.get('applied_program_id') if field == 'promotion_id' else values.get(field)
            if isinstance(local_id, (list, tuple)):
                local_id = local_id[0] if local_id else False
            if not local_id:
                continue
            record = self.env[model_name].browse(int(local_id)).exists()
            if not record:
                raise UserError(_('The selected %s is unavailable.') % option_names[field])
            record.check_access('read')
            code = record.code if 'code' in record._fields else False
            requested[model_name] = {'field': 'code' if code else 'name',
                                     'value': code or record.name}
            selected[field] = model_name
        options = config._native_call('get_sale_options_v2', requested=requested)['options'] if requested else {}
        choices = {}
        for field, model_name in selected.items():
            matches = options.get(model_name, [])
            if len(matches) != 1:
                raise UserError(_('The selected %s is missing or ambiguous on the branch.') % option_names[field])
            choices[field] = matches[0]['branch_id']
        lines = []
        for item in payload.get('lines') or []:
            vals = pos._pos_editable_line_vals(item)
            product = self.env['ab_product'].browse(int(vals.get('product_id') or 0)).exists()
            product.check_access('read')
            if not product or not product.active or not product.code:
                raise UserError(_('A valid product code is required.'))
            uom = self.env['ab_product_uom'].browse(int(vals.get('uom_id') or product.uom_id.id)).exists()
            if (not uom or uom.category_id != product.uom_category_id
                    or not math.isfinite(uom.factor) or uom.factor <= 0
                    or (product.only_default_sales_uom and uom != product.uom_id)):
                raise UserError(_('Invalid product unit.'))
            line = {'product_code': product.code, 'uom_factor': float(uom.factor),
                    'qty_str': str(vals.get('qty_str') or '1'),
                    'sell_price': float(vals.get('sell_price') or 0)}
            for name in ('target_sell_price', 'is_doctor_prescription_product',
                         'unavailable_reason', 'unavailable_reason_other'):
                if name in vals:
                    line[name] = vals[name]
            lines.append(line)
        audit = {name: values[name] for name in ('pos_hr_device_uid', 'pos_hr_device_name', 'pos_hr_device_ip')
                 if values.get(name)}
        return {'header': header, 'customer': customer_ref, 'employee': employee_ref,
                'choices': choices, 'lines': lines, 'audit': audit}


class BranchStockLine(models.Model):
    _inherit = 'ab_sales_line'

    def _recompute_inventory_json(self, crx=None):
        client = self.env['ab_sales_branch_client']
        for store in self.header_id.store_id:
            lines = self.filtered(lambda line: line.header_id.store_id == store)
            rows = client._stock(store, lines.product_id)
            for line in lines:
                line.inventory_json = {'data': [dict(row, store_id=store.id, product_id=line.product_id.id)
                    for row in rows if row['product_code'] == line.product_id.code]}


class BranchPos(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_product_details(self, store_id, product_id):
        response = super().pos_product_details(store_id, product_id)
        self.env['ab_sales_ui_api']._inventory_balance_store_ids(store_id)
        product = self.env['ab_product'].browse(int(product_id))
        product.check_access('read')
        store = self.env['ab_store'].browse(int(store_id))
        client = self.env['ab_sales_branch_client']
        try:
            rows = client._product_balance_snapshot(store, product)
            live = rows[0] if rows else {}
        except (AccessError, UserError):
            live = self.env['ab_sales_inventory']._product_sync_metadata(store, product).get(product.id, {})
            response['pos_balance_stale'] = True
        response['pos_balance'] = live.get('balance')
        response['pos_balance_last_sync_at'] = live.get('last_sync_at', False)
        response['balance'] = response['pos_balance']
        response.update(self.pos_cached_balance_totals([product_id], store_id, include_sync_metadata=True).get(int(product_id), {}))
        response['total_balance_unavailable'] = not response.get('total_refresh_success', False)
        response['sell_price'] = float(live.get('default_price') or product.default_price or 0.0)
        response['default_price'] = response['sell_price']
        return response


class BranchReturn(models.Model):
    _inherit = 'ab_sales_return_header'

    status = fields.Selection(selection_add=[('unknown', 'Unknown'), ('rejected', 'Rejected')],
                              ondelete={'unknown': 'set default', 'rejected': 'set default'})
    branch_contract_version = fields.Integer(string='Branch Contract Version', readonly=True, copy=False)
    branch_request_token = fields.Char(string='Branch Request Token', default=lambda self: str(uuid4()),
                                       copy=False, readonly=True, index=True)
    branch_return_id = fields.Integer(string='Branch Return ID', readonly=True, copy=False)
    return_employee_id = fields.Many2one(
        'ab_hr_employee', string='Return Employee', copy=False, ondelete='restrict',
        groups='base.group_system',
        domain="[('active', '=', True), ('costcenter_id.active', '=', True), ('costcenter_id.code', '!=', False)]",
        help='Employee responsible for a callcenter return submitted from the Administrator form. POS returns use the logged-in employee.',
    )

    branch_submission_payload = fields.Json(string='Branch Return Request', readonly=True, copy=False,
                                            groups='base.group_system')
    branch_request_revision = fields.Integer(default=1, readonly=True, copy=False)
    branch_cashier_entry_id = fields.Integer(string='Branch Cashier Entry ID', readonly=True, copy=False)
    branch_stock_sync_state = fields.Char(string='Branch Stock Sync State', readonly=True, copy=False)
    branch_push_message = fields.Text(string='Branch Response', readonly=True, copy=False)

    def _return_internal(self):
        return self.env.context.get('_ab_callcenter_return_workflow') is _CC_RETURN_WORKFLOW

    def _write_return_state(self, values):
        self.check_access('read')
        return self.sudo().with_context(_ab_callcenter_return_workflow=_CC_RETURN_WORKFLOW).write(values)

    @api.model_create_multi
    def create(self, vals_list):
        protected = {'branch_contract_version', 'branch_request_token', 'branch_return_id',
                     'branch_submission_payload', 'branch_cashier_entry_id',
                     'branch_stock_sync_state', 'branch_push_message'}
        if any(protected & vals.keys() or vals.get('status', 'prepending') != 'prepending'
               or vals.get('branch_request_revision', 1) != 1 for vals in vals_list):
            raise AccessError(_('Branch return identity cannot be changed manually.'))
        return super().create(vals_list)

    def write(self, vals):
        protected = {'branch_contract_version', 'branch_submission_payload', 'branch_request_revision', 'branch_return_id',
                     'branch_cashier_entry_id', 'branch_stock_sync_state', 'branch_request_token',
                     'branch_push_message', 'status'}
        if protected.intersection(vals) and not self._return_internal():
            raise AccessError(_('Branch return identity cannot be changed manually.'))
        if not self._return_internal() and any(header.sudo().branch_submission_payload and header.status != 'rejected'
                                               for header in self):
            if {'store_id', 'origin_header_id', 'notes', 'status'} & set(vals):
                raise UserError(_('This return request is frozen. Reconcile it on the branch.'))
        return super().write(vals)

    def _branch_sale(self):
        self.ensure_one()
        if self.branch_contract_version != 2:
            raise UserError(_('This historical return requires manual branch reconciliation.'))
        sale = self.env['ab_sales_header'].browse(int(self.origin_header_id or 0)).exists()
        sale.check_access('read')
        if not sale or sale.store_id != self.store_id or not sale.branch_header_id or sale.status != 'saved':
            raise UserError(_('Select a settled branch sale from this store.'))
        config = self.env['ab_sales_branch_client']._config(self.store_id)
        config._check_native_destination(sale.sudo().branch_submission_payload or {})
        return sale

    def _branch_snapshot(self, response):
        self.ensure_one()
        config = self.env['ab_sales_branch_client']._config(self.store_id)
        config._validate_identity(response)
        if response.get('contract_version') != 2 or response.get('branch_sale_id') != self._branch_sale().branch_header_id:
            raise UserError(_('The branch returned lines from another sale or store.'))
        existing = {line.branch_sale_line_id: line for line in self.line_ids}
        if (not isinstance(response.get('lines'), list)
                or any(not isinstance(row, dict) or type(row.get('branch_sale_line_id')) is not int
                       or row['branch_sale_line_id'] <= 0 for row in response['lines'])
                or len({row['branch_sale_line_id'] for row in response['lines']}) != len(response['lines'])):
            raise UserError(_('The branch returned lines from another sale or store.'))
        codes = [row.get('product_code') for row in response['lines']]
        products = self.env['ab_product'].search(fields.Domain('code', 'in', codes))
        by_code = {}
        for product in products:
            by_code.setdefault(product.code, self.env['ab_product'])
            by_code[product.code] |= product
        for row in response['lines']:
            product = by_code.get(row['product_code'], self.env['ab_product'])
            if len(product) != 1:
                raise UserError(_('Return product is missing or ambiguous in callcenter.'))
            factor = row.get('unit_factor')
            uom = self._find_uom_by_factor(product, factor)
            if (type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0
                    or not uom or not math.isclose(uom.factor, factor, rel_tol=0, abs_tol=1e-5)):
                raise UserError(_('Return product unit is missing in callcenter.'))
            batches = row.get('batches') or []
            if (not isinstance(batches, list) or any(
                   not isinstance(item, dict)
                   or type(item.get('branch_batch_source_id')) is not int
                   or type(item.get('remaining_qty')) not in (int, float)
                   or not math.isfinite(item['remaining_qty'])
                   or item['remaining_qty'] < 0 for item in batches)):
                raise UserError(_('The branch returned invalid return batches.'))
            available = min(row['remaining_qty'], sum(item['remaining_qty'] for item in batches))
            values = {'branch_sale_line_id': row['branch_sale_line_id'], 'product_id': product.id,
                      'uom_id': uom.id, 'source_uom_factor': factor, 'qty_sold': row['qty_sold'],
                      'qty_sold_source': row['qty_sold'], 'max_returnable_qty': available,
                      'max_returnable_source': available, 'sell_price': row['price'],
                      'branch_batch_options': batches}
            current = existing.get(row['branch_sale_line_id'])
            if current:
                if current.product_id != product:
                    raise UserError(_('Return product does not match the original sale line.'))
                current.write(values)
            else:
                self.env['ab_sales_return_line'].create(dict(values, header_id=self.id, qty_str='0'))

    def _branch_selections(self):
        self.ensure_one()
        lines = []
        for line in self.line_ids.filtered(lambda row: row.qty > 0):
            allowed = {item['branch_batch_source_id']: item['remaining_qty']
                       for item in line.branch_batch_options or []}
            if (line.branch_batch_source_id not in allowed
                    or line.qty * line.uom_id.factor > allowed[line.branch_batch_source_id] * line.source_uom_factor + 0.000001):
                raise UserError(_('Select a verified branch batch for each return line.'))
            lines.append({'branch_sale_line_id': line.branch_sale_line_id,
                          'branch_batch_source_id': line.branch_batch_source_id,
                          'qty': float(line.qty), 'unit_factor': float(line.uom_id.factor)})
        if not lines:
            raise UserError(_('Select a positive return quantity.'))
        return lines

    def action_load_lines(self):
        self.ensure_one()
        self.check_access('write')
        sale = self._branch_sale()
        if self.status != 'prepending' or self.sudo().branch_submission_payload:
            raise UserError(_('This return is already submitted. Refresh its branch status.'))
        config = self.env['ab_sales_branch_client']._config(self.store_id)
        response = config._native_call('prepare_stock_return', branch_sale_id=sale.branch_header_id)
        self._branch_snapshot(response)
        self.write({'total_sales_net': sale.total_net_amount})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': self.env.context.get('curr_target', 'current')}

    def action_set_pending(self):
        for header in self:
            header.action_push_to_eplus_return()
        return True

    def _branch_return_employee_reference(self):
        self.ensure_one()
        session_token = self.env.context.get('ab_return_session_token')
        if session_token:
            return_api = self.env['ab_sales_return_ui_api']
            if ('ab_employee_access_sales_pos_api' not in self.env.registry
                    or not hasattr(return_api, '_validate_return_employee_session')):
                raise UserError(_('Employee POS sessions are not available. Contact support.'))
            session = self.env['ab_employee_access_sales_pos_api']._get_session(session_token, states=['active'])
            if session.service_user_id != self.env.user:
                raise AccessError(_('The employee POS session belongs to another user.'))
            session = return_api._validate_return_employee_session(self.id, session_token, states=['active'])
            employee = self.env['ab_hr_employee'].browse(session.employee_id.id)
        elif self.env.user.has_group('base.group_system'):
            employee = self.return_employee_id
        else:
            raise UserError(_('Log in to an active employee POS session before submitting this callcenter return.'))
        return self.env['ab_sales_branch_client']._employee_reference(employee.exists())

    @contextmanager
    def _branch_return_attempt(self):
        self.check_access('write')
        with self.env.registry.cursor() as lock_cr:
            lock_cr.execute('SELECT pg_try_advisory_lock(%s, %s)', (190811, self.id))
            if not lock_cr.fetchone()[0]:
                raise UserError(_('This bill is being submitted. Retry shortly using the same bill.'))
            try:
                self.invalidate_recordset()
                self.line_ids.invalidate_recordset()
                self.lock_for_update()
                yield
            finally:
                lock_cr.execute('SELECT pg_advisory_unlock(%s, %s)', (190811, self.id))

    def _apply_branch_return_status(self, result):
        self.ensure_one()
        config = self.env['ab_sales_branch_client']._config(self.store_id)
        config._validate_identity(result)
        if (result.get('contract_version') != 2 or result.get('token') != self.branch_request_token
                or result.get('request_revision') != self.branch_request_revision
                or result.get('status') not in ('unknown', 'rejected', 'pending', 'saved')
                or type(result.get('branch_return_id')) is not int
                or type(result.get('cashier_entry_id')) is not int):
            raise UserError(_('The branch returned invalid return status.'))
        if ((self.branch_return_id and result['branch_return_id'] != self.branch_return_id)
                or (self.status == 'saved' and result['status'] != 'saved')
                or (self.status == 'pending' and result['status'] not in ('pending', 'saved'))):
            raise UserError(_('The branch returned invalid return status.'))
        if result['status'] in ('pending', 'saved') and result['branch_return_id'] <= 0:
            raise UserError(_('The branch returned invalid return status.'))
        if result['status'] == 'saved' and result['cashier_entry_id'] <= 0:
            raise UserError(_('The branch returned invalid return status.'))
        self._write_return_state({'branch_return_id': result['branch_return_id'],
                                  'branch_cashier_entry_id': result['cashier_entry_id'],
                                  'branch_stock_sync_state': result.get('stock_sync_state') or False,
                                  'status': result['status'], 'branch_push_message': result.get('message') or False})

    def action_push_to_eplus_return(self):
        self.ensure_one()
        employee = self._branch_return_employee_reference()
        with self._branch_return_attempt():
            return self._submit_native_return(employee)

    def _submit_native_return(self, employee):
        sale = self._branch_sale()
        client = self.env['ab_sales_branch_client']
        config = client._config(self.store_id)
        frozen = self.sudo().branch_submission_payload
        first_attempt = not frozen
        if first_attempt:
            if self.branch_return_id or self.sales_return_id or self.f_transaction_id:
                raise UserError(_('This historical return requires manual branch reconciliation.'))
            config._require_native_write()
            frozen = {**config._native_destination(),
                      'contract_version': 2, 'branch_sale_id': sale.branch_header_id,
                      'token': self.branch_request_token, 'lines': self._branch_selections(),
                      'employee': employee,
                      'notes': self.notes or '', 'request_revision': self.branch_request_revision}
        else:
            config._check_native_destination(frozen)
            row = config._native_document_status(self.branch_request_token)
            if row.get('request_revision') == self.branch_request_revision:
                self._apply_branch_return_status(row)
                if self.status in ('pending', 'saved'):
                    return True
                if self.status == 'rejected':
                    candidate = dict(frozen, lines=self._branch_selections(), notes=self.notes or '')
                    if candidate == frozen:
                        return True
                    frozen = dict(candidate, request_revision=self.branch_request_revision + 1)
            config._require_native_write()
        self._write_return_state({'branch_submission_payload': frozen, 'status': 'unknown',
                                  'branch_request_revision': frozen['request_revision']})
        self.env.cr.commit()
        self.lock_for_update()
        try:
            result = config._native_call('submit_stock_return', **{
                key: frozen[key] for key in ('branch_sale_id', 'token', 'lines', 'employee',
                                             'notes', 'request_revision')})
            self._apply_branch_return_status(result)
        except BranchBeforeDispatch:
            if first_attempt:
                self._write_return_state({'branch_submission_payload': False, 'status': 'prepending'})
            self.env.cr.commit()
            raise
        return True

    def _refresh_native_return(self, request_timeout=None):
        self.ensure_one()
        frozen = self.sudo().branch_submission_payload
        if not frozen:
            return
        config = self.env['ab_sales_branch_client']._config(self.store_id)
        config._check_native_destination(frozen)
        row = config._native_document_status(self.branch_request_token, request_timeout=request_timeout)
        if row.get('request_revision') == self.branch_request_revision:
            self.sudo().lock_for_update()
            self.invalidate_recordset()
            if row.get('request_revision') == self.branch_request_revision:
                self._apply_branch_return_status(row)

    @api.model
    def refresh_return_statuses(self, domain=None):
        domain = fields.Domain(domain or []).optimize(self).map_conditions(
            lambda condition: fields.Domain.TRUE if condition.field_expr == 'status' else condition)
        pending = (fields.Domain('branch_contract_version', '=', 2)
                   & (fields.Domain('status', 'in', ('unknown', 'pending'))
                      | (fields.Domain('status', '=', 'saved')
                         & fields.Domain('branch_stock_sync_state', 'in', ('queued', 'attention')))))
        headers = self.search(domain & pending)
        errors = []
        for header in headers:
            config = self.env['ab_sales_branch_rpc_config'].sudo().search(
                fields.Domain('store_id', '=', header.store_id.id)
                & fields.Domain('active', '=', True), limit=1)
            if config and not config._status_poll_allowed():
                errors.append(_('%s: return status refresh unavailable; showing local returns.')
                              % header.store_id.display_name)
                continue
            try:
                with self.env.cr.savepoint():
                    header._refresh_native_return(request_timeout=STATUS_POLL_TIMEOUT)
                if config:
                    config._status_poll_succeeded()
            except (AccessError, UserError):
                if config:
                    config._status_poll_failed()
                errors.append(_('%s: return status refresh unavailable; showing local returns.')
                              % header.store_id.display_name)
            except Exception:
                if config:
                    config._status_poll_failed()
                raise
        return {'unavailable_branches': list(dict.fromkeys(errors))}

    def _return_router_mode(self, source_header=False):
        return 'original', self.env['ab_sales_header']


class BranchReturnPreview(models.TransientModel):
    _inherit = 'ab_sales_return_ui_api'

    @api.model
    def get_state(self, return_header_id, **kwargs):
        header = self._get_return_header(return_header_id)
        if header.status in ('unknown', 'pending'):
            try:
                with self.env.cr.savepoint():
                    header._refresh_native_return()
            except (AccessError, UserError):
                pass
        return super().get_state(return_header_id, **kwargs)


class BranchReturnLine(models.Model):
    _inherit = 'ab_sales_return_line'

    branch_sale_line_id = fields.Integer(string='Branch Sale Line ID', readonly=True, copy=False)
    branch_batch_source_id = fields.Integer(string='Branch Batch Source ID', copy=False)
    branch_batch_options = fields.Json(string='Verified Branch Batches', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        headers = self.env['ab_sales_return_header'].browse([
            int(vals['header_id']) for vals in vals_list if vals.get('header_id')])
        if any(header.sudo().branch_submission_payload and header.status != 'rejected' for header in headers):
            raise UserError(_('This return request is frozen. Reconcile it on the branch.'))
        return super().create(vals_list)

    def write(self, vals):
        if any(line.header_id.sudo().branch_submission_payload and line.header_id.status != 'rejected'
               for line in self):
            raise UserError(_('This return request is frozen. Reconcile it on the branch.'))
        return super().write(vals)

    def unlink(self):
        if any(line.header_id.sudo().branch_submission_payload and line.header_id.status != 'rejected'
               for line in self):
            raise UserError(_('This return request is frozen. Reconcile it on the branch.'))
        return super().unlink()


class BranchStoreStatus(models.TransientModel):
    _inherit = 'ab_sales_ui_api'

    @api.model
    def pos_store_status(self, store_id=None):
        client = self.env['ab_sales_branch_client']
        if not store_id:
            return False
        store = self.env['ab_store'].browse(int(store_id)).exists()
        store.check_access('read')
        config = client._config(store)
        if config.enrollment_state != 'ready':
            raise UserError(_('Verify and activate the branch connection before using it.'))
        return config._native_capabilities().get('version') == 2
