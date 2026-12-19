from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HistoricalCashier(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    @api.model
    def _fetch_pending_return_headers_from_odoo(self, store, limit):
        native = super()._fetch_pending_return_headers_from_odoo(store, limit)
        originals = self.env['ab_sales_header']._search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
            & fields.Domain('sales_stock_sale', '=', False) & fields.Domain('posted_at', '=', False),
        )
        history = self.env['ab_sales_return_header'].search(
            fields.Domain('store_id', '=', store.id) & self._settleable_returns_domain()
            & fields.Domain('sales_stock_return', '=', True) & fields.Domain('sync_state', '=', 'received')
            & fields.Domain('origin_header_id', 'in', originals), order='create_date desc, id desc', limit=int(limit),
        )
        verified_history = history.filtered(lambda record: record._historical_refund_verified())
        return (native | verified_history).sorted(
            lambda record: (record.create_date, record.id), reverse=True,
        )[:int(limit)]

    @api.model
    def _journal_refund_header(self, store, return_id):
        record = self._get_cashier_return_header(store, return_id)
        if not record or not record._is_historical_stock_return():
            return super()._journal_refund_header(store, return_id)
        if not record._historical_refund_verified() or (record.status != 'saved' and not record._can_settle_return_stock()):
            raise ValidationError(self.env._('Central must confirm this historical return before the refund.'))
        return record
