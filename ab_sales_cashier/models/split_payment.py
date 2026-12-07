from decimal import Decimal
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .wallet import money


class Allocation(models.Model):
    _name = 'ab_sales_payment'
    _description = 'Bill Wallet Allocation'
    _order = 'id desc'

    reference = fields.Char(required=True, readonly=True, default=lambda self: str(uuid4()))
    payment_id = fields.Many2one('ab_sales_native_payment', required=True, ondelete='restrict', index=True)
    wallet_id = fields.Many2one('ab_wallet', required=True, ondelete='restrict')
    store_id = fields.Many2one(related='payment_id.store_id', store=True, index=True)
    employee_id = fields.Many2one(related='payment_id.employee_id', store=True)
    sale_id = fields.Many2one(related='payment_id.sale_id', store=True)
    return_id = fields.Many2one(related='payment_id.return_id', store=True)
    amount = fields.Float(required=True, digits=(18, 4))
    historical = fields.Boolean(readonly=True)
    prepared_ref = fields.Char(readonly=True)
    shift_reference = fields.Char(readonly=True, index=True)
    _key_unique = models.Constraint('UNIQUE(reference)', 'Allocation references must be unique.')
    _wallet_unique = models.Constraint('UNIQUE(payment_id,wallet_id)', 'Use one allocation per wallet.')

    def _events(self, currency):
        totals = {}
        events = []
        for line in self.sorted('id'):
            payment = line.payment_id
            amount = money(line.amount, currency)
            totals[payment] = totals.get(payment, Decimal(0)) + amount
            events.append(
                dict(
                    key=line.reference,
                    wallet=line.wallet_id.reference,
                    kind=payment.kind,
                    document=(line.return_id or line.sale_id).id,
                    amount=str(amount),
                    due=str(abs(money(currency.round(payment.amount), currency))),
                )
            )
        if any(total != money(currency.round(p.amount), currency) for p, total in totals.items()):
            raise ValidationError(_('Incomplete payment allocations.'))
        return events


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


class Settlement(models.Model):
    _inherit = 'ab_sales_native_payment'

    balance_after = fields.Float(groups='ab_sales.group_ab_sales_manager,base.group_system')

    def _settle_transaction(self, sale, return_header=False):
        # Other native settlement entry points also use the cashier journal.
        return self.env['ab_sales_cashier_header']._settle(sale, return_header)


class CashBalance(models.Model):
    _inherit = 'ab_sales_native_cash_balance'
    amount = fields.Float(groups='ab_sales.group_ab_sales_manager,base.group_system')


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
