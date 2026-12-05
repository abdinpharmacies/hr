"""Keep the installed journal's enrollment and transport checks for online POS actions."""
from odoo import models


class PurchaseReceiptPOS(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _online_stock_store(self, store_id):
        return self.env['ab_sales_backend']._check_branch_store_access(store_id)

    def _check_online_stock_ready(self, store):
        self.env['ab_branch_sync_operation']._check_enrolled_store(store)

    def _online_stock_request(self, action, body):
        return self.env['ab_branch_sync_operation']._request(action, body)
