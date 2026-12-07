from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class DrawerControl(models.Model):
    """Local delivery cursor, not a second shift ledger. All operations lock this row."""

    _name = 'ab_cashier_handover_cursor'
    _description = 'Cashier Handover Delivery Cursor'
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    destination = fields.Char(required=True)
    employee_id = fields.Many2one('ab_hr_employee', ondelete='restrict')
    previous_ref = fields.Char(default='initial', required=True)
    previous_employee_id = fields.Many2one('ab_hr_employee', ondelete='restrict')
    reference = fields.Char(required=True, default=lambda self: str(uuid4()))
    opened_at = fields.Datetime(default=fields.Datetime.now, required=True)
    cutoff = fields.Char()
    revision = fields.Integer(default=0)
    _store_unique = models.Constraint('UNIQUE(store_id)', 'This drawer is already enabled.')

    @api.model
    def _for_store(self, store):
        return self.sudo().search(fields.Domain('store_id', '=', store.id), limit=1)

    def _lock(self):
        self.ensure_one()
        self._check_destination()
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        self.write({'revision': self.revision + 1})

    def _check_destination(self):
        if self.destination != self.env['ab_sales_inventory']._offline_destination():
            raise AccessError(_('The drawer destination must match its enrolled Central.'))


class Cutover(models.TransientModel):
    _name = 'ab_cashier_wallet_cutover'
    _description = 'Reconcile Historical Drawer'
    store_id = fields.Many2one('ab_store', required=True)
    historical_wallet_id = fields.Many2one('ab_wallet', string='Verified Historical Cash Wallet')
    reconciled = fields.Boolean(string='Prior collections reconciled and drawer opening is zero')

    def action_enable(self):
        self.ensure_one()
        raise ValidationError(_('Use a cashier journal opening instead.'))


class Store(models.Model):
    _inherit = 'ab_store'

    cashier_handover_cursor_ids = fields.One2many(
        'ab_cashier_handover_cursor', 'store_id', groups='base.group_system'
    )
