from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


def money(value, currency):
    """Validate exactly representable currency amounts; never round an allocation silently."""
    try:
        if len(str(value)) > 32:
            raise ValueError
        amount = Decimal(str(value))
        step = Decimal(str(currency.rounding))
        if not amount.is_finite() or amount.copy_abs() > 10**12 or amount % step:
            raise ValueError
        return amount
    except (ValueError, InvalidOperation):
        raise ValidationError(_('Enter a valid amount in the store currency.')) from None


class CashierWallet(models.Model):
    _name = 'ab_wallet'
    _description = 'Cashier Wallet'
    _order = 'sequence, name, id'

    name = fields.Char(required=True)
    reference = fields.Char(required=True, readonly=True, copy=False, default=lambda self: str(uuid4()))
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    cash = fields.Boolean(string='Cash Wallet')
    allow_collection = fields.Boolean(default=True)
    allow_return = fields.Boolean()
    is_relay_account = fields.Boolean(string='Can Receive Handover Transfers')
    show_balance_to_cashier = fields.Boolean()
    store_ids = fields.Many2many('ab_store', 'ab_wallet_store_rel', 'wallet_id', 'store_id')
    replication_source_id = fields.Integer(string='Source Wallet ID', readonly=True, copy=False)
    _unique_reference = models.Constraint('unique(reference)', 'Wallet references must be unique.')

    @api.model
    def _eligible_store_domain(self, store):
        store.ensure_one()
        # An old catalog cache with its last assignment removed is not a verified global wallet.
        return (fields.Domain('active', '=', True) & fields.Domain('replication_source_id', '>', 0)
                & (fields.Domain('store_ids', '=', False) | fields.Domain('store_ids', 'in', store.ids)))

    @api.model
    def _operation_wallets(self, store, refund=False):
        Wallet = self.sudo().with_context(active_test=True)
        wallets = Wallet.search(self._eligible_store_domain(store) &
                                fields.Domain('allow_return' if refund else 'allow_collection', '=', True))
        if not wallets:
            if not Wallet.search_count([], limit=1):
                raise ValidationError(_('No active wallets are available on this branch. Configure wallets on Central and run wallet replication.'))
            if refund:
                raise ValidationError(_('No wallet is available for this store for refunds.'))
            raise ValidationError(_('No wallet is available for this store for collections.'))
        return wallets

    @api.constrains('reference', 'name')
    def _check_wallet_identity(self):
        for wallet in self:
            try:
                valid = bool(wallet.name.strip()) and str(UUID(wallet.reference)) == wallet.reference
            except (TypeError, ValueError, AttributeError):
                valid = False
            if not valid:
                raise ValidationError(_('Enter a wallet name and a valid wallet reference.'))

    def write(self, vals):
        if 'reference' in vals:
            raise ValidationError(_('A wallet reference cannot change.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_archived(self):
        raise ValidationError(_('Archive the wallet instead of deleting it.'))
