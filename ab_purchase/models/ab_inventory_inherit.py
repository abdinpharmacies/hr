from odoo import fields, models


class Inventory(models.Model):
    _inherit = 'ab_inventory'

    model_ref = fields.Selection(selection_add=[
        ('ab_purchase_line', 'Purchase Line'),
        ('ab_purchase_notice_line', 'Purchase Notice Line'),
    ],
        required=True,
        ondelete={
            'ab_purchase_line': 'set default',
            'ab_purchase_notice_line': 'set default',
        })

    def btn_pending_store(self):
        if self.has_access('write'):
            return super().btn_pending_store()
        self.ensure_one()
        self.check_access('read')
        self.env['ab_inventory_process'].check_access('write')
        self.lock_for_update()
        self.invalidate_recordset(['status', 'model_ref'])
        if self.model_ref not in ('ab_purchase_line', 'ab_purchase_notice_line') or self.status != 'pending_main':
            self.check_access('write')
        return super(Inventory, self.sudo()).btn_pending_store()
