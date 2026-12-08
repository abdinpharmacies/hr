from hashlib import sha256
import json
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.addons.ab_odoo_connect.json2 import connection_parameters
from odoo.exceptions import AccessError, ValidationError


class DrawerControl(models.Model):
    """Local delivery cursor, not a second shift ledger. All operations lock this row."""

    _name = 'ab_cashier_handover_cursor'
    _description = 'Cashier Handover Delivery Cursor'
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    destination = fields.Char(required=True, default='local')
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
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        self.write({'revision': self.revision + 1})

    def _delivery_destination(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        current = inventory._offline_destination()
        cfg = connection_parameters(self.env)
        # The UUID-to-HDD transition is safe only for the same URL, database,
        # and replica. Pin the new value only after Central authenticates it.
        old = sha256(json.dumps([
            cfg['origin'], cfg['url'], cfg['database'], inventory._offline_replica().db_serial,
        ]).encode()).hexdigest()
        if self.destination not in ('local', current, old):
            raise AccessError(_('The drawer destination must match its enrolled Central.'))
        return current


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
