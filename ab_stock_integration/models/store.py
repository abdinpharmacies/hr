from odoo import models


class Store(models.Model):
    _inherit = 'ab_store'

    def _check_integration_scope(self):
        self.check_access('read')
        for store in self:
            self.env['ab_inventory_process']._check_store(store.id)
        return self

    def _lock_stock_scope(self):
        self.env['ab_inventory_process']._lock_stores(self.ids)
