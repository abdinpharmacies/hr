from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class NativeCashier(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _stock_cashier_scope(self, store):
        self._require_cashier_entry_access()
        return self.env['ab_sales_inventory']._sales_stock_scope(store)

    def _stock_cashier_session(self, store, token):
        self._stock_cashier_scope(store)
        session, _permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
            store.id, token, 'allow_cashier_screen')
        self.env['ab_employee_access_sales_pos_api']._check_service_user(session.store_id)
        return session

    @api.model
    def _resolve_cashier_context(self, session_token=False, store_id=None, require_connection=False):
        session, profile, store = super()._resolve_cashier_context(
            session_token=session_token, store_id=store_id, require_connection=require_connection)
        self._stock_cashier_session(store, session_token)
        return session, profile, store

    @api.model
    def _fetch_pending_sale_headers_from_odoo(self, store, limit):
        self._stock_cashier_scope(store)
        return self.env['ab_sales_header'].search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('sales_stock_sale', '=', True)
            & self._settleable_sales_domain(), order='id desc', limit=int(limit))

    def _settleable_sales_domain(self):
        sync_domain = fields.Domain('sync_state', 'in', ['received', 'waiting_stock']) | fields.Domain(
            'sales_offline_waiting', '=', True) | self._local_stock_pending_domain()
        return fields.Domain('status', '=', 'pending') & sync_domain

    def _local_stock_pending_domain(self):
        return fields.Domain('sync_state', '=', 'queued') & fields.Domain('sales_outbox_sequence', '>', 0)

    def _settleable_returns_domain(self):
        return fields.Domain('status', '=', 'pending') & (
            fields.Domain('sync_state', '=', 'received') | self._local_stock_pending_domain())

    @api.model
    def _pending_sales_source_odoo(self, store, limit):
        return [self._pending_sale_header_payload_from_odoo(header)
                for header in self._fetch_pending_sale_headers_from_odoo(store, limit)]

    @api.model
    def _get_cashier_sale_header_from_odoo(self, store, invoice_id, pending_only=False):
        self._stock_cashier_scope(store)
        domain = (fields.Domain('id', '=', int(invoice_id)) & fields.Domain('store_id', '=', store.id)
                  & fields.Domain('sales_stock_sale', '=', True))
        if pending_only:
            domain &= self._settleable_sales_domain()
        return self.env['ab_sales_header'].search(domain, limit=1)

    @api.model
    def _get_cashier_sale_header_for_print(self, store, invoice_id):
        return self._get_cashier_sale_header_from_odoo(store, invoice_id)

    @api.model
    def _fetch_pending_return_headers_from_odoo(self, store, limit):
        self._stock_cashier_scope(store)
        originals = self.env['ab_sales_header']._search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('sales_stock_sale', '=', True)
            & fields.Domain('status', '=', 'saved'))
        domain = (fields.Domain('store_id', '=', store.id) & self._settleable_returns_domain()
                  & fields.Domain('sales_stock_return', '=', True)
                  & fields.Domain('origin_header_id', 'in', originals))
        return self.env['ab_sales_return_header'].search(domain, order='create_date desc, id desc', limit=int(limit))

    @api.model
    def _journal_refund_header(self, store, return_id):
        record = self._get_cashier_return_header(store, return_id)
        if not record:
            raise ValidationError(_('Return not found for this store.'))
        if record.status != 'saved' and not record._can_settle_return_stock():
            raise ValidationError(_('Post the inventory return before issuing its refund.'))
        original = record._origin_sale()
        if not (original.sales_stock_sale and original.status == 'saved'):
            raise ValidationError(_('The original invoice must be settled before issuing a refund.'))
        return record

    @api.model
    def _get_cashier_return_header(self, store, return_id, pending_only=False):
        self._stock_cashier_scope(store)
        domain = (fields.Domain('store_id', '=', store.id) & fields.Domain('id', '=', int(return_id))
                  & fields.Domain('sales_stock_return', '=', True))
        if pending_only:
            domain &= self._settleable_returns_domain()
        return self.env['ab_sales_return_header'].search(domain, limit=1)


class NativeCashClose(models.Model):
    _name = 'ab_sales_native_cash_close'
    _description = 'Native Cashier Count'
    _order = 'id desc'

    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict')
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    cashier_id = fields.Many2one('res.users', required=True, readonly=True)
    expected_amount = fields.Float(readonly=True, digits=(18, 4))
    counted_amount = fields.Float(readonly=True, digits=(18, 4))
    difference = fields.Float(readonly=True, digits=(18, 4))

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Cash counts are recorded through the cashier closing screen.'))

    def write(self, vals):
        raise AccessError(_('Recorded cash counts cannot be changed.'))

    def unlink(self):
        raise AccessError(_('Recorded cash counts cannot be deleted.'))
