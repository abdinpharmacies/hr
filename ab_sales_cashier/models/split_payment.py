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

    @api.model
    def _online_drawer(self, store):
        # Callers have checked the cashier session for this store.
        store._lock_stock_scope()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or store not in replica.allowed_sales_store_ids:
            raise AccessError(_('Store is not enrolled for this branch.'))
        cursor = self._for_store(store)
        if cursor:
            cursor._check_destination()
            return cursor
        if not inventory._offline_client():
            raise ValidationError(_('Configure the Central connection first.'))
        domain = fields.Domain('store_id', '=', store.id)
        if (self.env['ab_sales_native_payment'].sudo().search_count(domain, limit=1)
                or self.env['ab_sales_native_cash_balance'].sudo().search_count(domain & fields.Domain('amount', '!=', 0), limit=1)
                or ('ab_sales_cash_drawer' in self.env and self.env['ab_sales_cash_drawer']._for_store(store))):
            raise ValidationError(_('Reconcile the previous drawer before starting online handover for this store.'))
        return self.sudo().create(dict(store_id=store.id, destination=inventory._offline_destination()))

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

    def _record_legacy_drawer_amount(self, store, amount):
        return False

    def _settle_transaction(self, sale, return_header=False):
        store = sale.store_id
        session = self.env['ab_sales_cashier_api']._wallet_session(
            store, self.env.context.get('native_cashier_session_token')
        )
        cursor = self.env['ab_cashier_handover_cursor']._online_drawer(store)
        cursor._lock()
        if cursor.employee_id and cursor.employee_id != session.employee_id:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        document = return_header or sale
        document.check_access('read')
        key = ('refund:' if return_header else 'payment:') + str(document.id)
        if self.sudo().search_count(fields.Domain('operation_key', '=', key), limit=1):
            return super()._settle_transaction(sale, return_header)
        wallets = self.env['ab_wallet']._operation_wallets(store, refund=bool(return_header))
        rows = self.env.context.get('cashier_allocations')
        if not isinstance(rows, list) or len(rows) > 200:
            raise ValidationError(_('Enter the wallet allocation for this bill.'))
        currency = store.company_id.currency_id or self.env.company.currency_id
        due = money(
            currency.round(return_header.native_refund if return_header else sale.native_totals['total_bill_net']),
            currency,
        )
        amounts = {}
        for row in rows:
            if (
                not isinstance(row, dict)
                or type(row.get('wallet_id')) is not int
                or row['wallet_id'] not in wallets.ids
                or row['wallet_id'] in amounts
            ):
                raise ValidationError(_('Invalid wallet allocation.'))
            value = money(row.get('amount'), currency)
            if value <= 0:
                raise ValidationError(_('Invalid wallet allocation.'))
            amounts[row['wallet_id']] = value
        if sum(amounts.values()) != due:
            raise ValidationError(_('Wallet amounts must equal the bill total.'))
        payment, created = super()._settle_transaction(sale, return_header)
        if created:
            self.env['ab_sales_payment'].sudo().create(
                [
                    dict(payment_id=payment, wallet_id=w, amount=-v if return_header else v)
                    for w, v in amounts.items()
                ]
            )
            cursor.employee_id = session.employee_id
        return payment, created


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
        if not self.env.user.has_group('base.group_system') or not self.reconciled:
            raise AccessError(_('Confirm the reconciled drawer opening before cutover.'))
        store = self.store_id
        store._lock_stock_scope()
        inventory = self.env['ab_sales_inventory']
        if store not in inventory._offline_replica().allowed_sales_store_ids or not inventory._offline_client():
            raise ValidationError(_('This store cannot switch handover workflows.'))
        if (
            not self.env['ab_sales_inventory']._offline_enabled()
            or not self.env['ab_sales_backend']._is_native(store.id)
            or self.env['ab_cashier_handover_cursor']._for_store(store)
            or ('ab_sales_cash_drawer' in self.env and self.env['ab_sales_cash_drawer']._for_store(store))
        ):
            raise ValidationError(_('This store cannot switch handover workflows.'))
        Wallet = self.env['ab_wallet'].sudo()
        if not Wallet.search_count(
            self.env['ab_wallet']._eligible_store_domain(store) & fields.Domain('allow_collection', '=', True)
        ):
            raise ValidationError(_('No collection wallets are configured.'))
        payments = self.env['ab_sales_native_payment'].sudo().search(fields.Domain('store_id', '=', store.id))
        if payments:
            wallet = self.historical_wallet_id
            if (
                not wallet.cash
                or not wallet.filtered_domain(Wallet._eligible_store_domain(store))
                or (
                    'ab_sales_cash_event' in self.env
                    and self.env['ab_sales_cash_event']
                    .sudo()
                    .search_count(fields.Domain('payment_id', 'in', payments.ids), limit=1)
                )
            ):
                raise ValidationError(_('Historical payment methods must be verified before cutover.'))
            self.env['ab_sales_payment'].sudo().create(
                [dict(payment_id=p.id, wallet_id=wallet.id, amount=p.amount, historical=True) for p in payments]
            )
        self.env['ab_cashier_handover_cursor'].sudo().create(
            dict(store_id=store.id, destination=self.env['ab_sales_inventory']._offline_destination())
        )
        return {'type': 'ir.actions.act_window_close'}


class Store(models.Model):
    _inherit = 'ab_store'

    cashier_handover_cursor_ids = fields.One2many(
        'ab_cashier_handover_cursor', 'store_id', groups='base.group_system'
    )
