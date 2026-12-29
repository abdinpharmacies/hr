"""Cashier subledger. The account and journal schema is shared with Central."""

from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.addons.ab_sales.models.offline_sales import SYNC_STATES


UNRESOLVED_COLLECT_TO_ACCOUNTS = 'ab_sales_cashier.unresolved_collect_to_accounts'


def amount(value):
    try:
        value = Decimal(str(value))
        if not value.is_finite() or abs(value) >= 10**13 or value != value.quantize(Decimal('.01')):
            raise ValueError
        return value
    except (InvalidOperation, ValueError):
        raise ValidationError(_('Enter a valid amount with at most two decimal places.')) from None


class Account(models.Model):
    _name = 'ab_sales_cashier_account'
    _description = 'Cashier Account'
    _order = 'sequence, code, id'

    reference = fields.Char(required=True, readonly=True, copy=False, default=lambda self: str(uuid4()))
    code = fields.Char(required=True)
    name = fields.Char(required=True)
    account_type = fields.Selection(
        [
            ('cash', 'Cash'),
            ('wallet', 'Wallet'),
            ('treasury', 'Treasury'),
            ('central', 'Central'),
            ('short_over', 'Short/Over'),
        ],
        required=True,
        default='wallet',
    )
    store_ids = fields.Many2many('ab_store')
    collect_to_ids = fields.Many2many(
        'ab_sales_cashier_account',
        relation='ab_sales_cashier_account_collect_to_rel',
        column1='source_account_id',
        column2='destination_account_id',
        string='Transfer Destinations',
    )
    is_cash = fields.Boolean(compute='_compute_cash', store=True)
    allow_collection = fields.Boolean(compute='_compute_collection', store=True, readonly=False, precompute=True)
    allow_refund = fields.Boolean(compute='_compute_refund', store=True, readonly=False, precompute=True)
    show_balance_to_cashier = fields.Boolean(
        compute='_compute_visible', store=True, readonly=False, precompute=True
    )
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    notes = fields.Char()
    _reference_unique = models.Constraint('UNIQUE(reference)', 'Account reference must be unique.')
    _code_unique = models.Constraint('UNIQUE(code)', 'Account code must be unique.')

    @api.depends('account_type')
    def _compute_cash(self):
        for row in self:
            row.is_cash = row.account_type == 'cash'

    @api.depends('account_type')
    def _compute_collection(self):
        for row in self:
            row.allow_collection = row.account_type in ('cash', 'wallet')

    @api.depends('account_type')
    def _compute_refund(self):
        for row in self:
            row.allow_refund = row.account_type == 'cash'

    @api.depends('account_type')
    def _compute_visible(self):
        for row in self:
            row.show_balance_to_cashier = row.account_type != 'cash'

    @api.constrains('reference')
    def _check_reference(self):
        for row in self:
            try:
                if str(UUID(row.reference)) != row.reference:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValidationError(_('Invalid account reference.')) from None

    def write(self, vals):
        if 'reference' in vals:
            raise ValidationError(_('Account reference cannot change.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _archive_only(self):
        raise ValidationError(_('Archive the account instead of deleting it.'))

    @api.model
    def _store_domain(self, store):
        store.ensure_one()
        return fields.Domain('store_ids', '=', False) | fields.Domain('store_ids', 'in', store.ids)

    @api.model
    def _operation_wallets(self, store, refund=False):
        Account = self.sudo().with_context(active_test=True)
        accounts = Account.search(
            self._store_domain(store)
            & fields.Domain('account_type', 'in', ('wallet', 'cash'))
            & fields.Domain('allow_refund' if refund else 'allow_collection', '=', True)
        )
        if not accounts:
            raise ValidationError(_('No active cashier cash/wallet available'))
        return accounts


class Header(models.Model):
    _name = 'ab_sales_cashier_header'
    _description = 'Cashier Journal Entry'
    _rec_name = 'reference'
    _order = 'id desc'

    reference = fields.Char(required=True, readonly=True, copy=False, default=lambda self: str(uuid4()))
    origin_uuid = fields.Char(required=True)
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict', index=True)
    employee_id = fields.Many2one('ab_hr_employee', ondelete='restrict')
    posted_by = fields.Many2one('res.users', ondelete='restrict')
    entry_serial = fields.Integer()
    shift_serial = fields.Integer(required=True)
    entry_type = fields.Selection(
        [
            ('opening', 'Opening'),
            ('payment', 'Payment'),
            ('refund', 'Refund'),
            ('handover', 'Handover'),
            ('treasury_to_central', 'Treasury to Central'),
        ],
        required=True,
    )
    state = fields.Selection([('draft', 'Draft'), ('posted', 'Posted')], required=True, default='draft')
    payment_date = fields.Datetime(required=True, default=fields.Datetime.now)
    posted_at = fields.Datetime()
    sale_id = fields.Many2one('ab_sales_header', ondelete='restrict')
    return_id = fields.Many2one('ab_sales_return_header', ondelete='restrict')
    previous_handover_ref = fields.Char()
    cutoff_entry_serial = fields.Integer()
    handover_id = fields.Many2one('ab_sales_cashier_header', readonly=True, index=True, ondelete='restrict')
    notes = fields.Char()
    line_ids = fields.One2many('ab_sales_cashier_line', 'header_id')
    sync_state = fields.Selection(SYNC_STATES, readonly=True, copy=False, index=True)
    close_report = fields.Json(readonly=True, copy=False)
    delivery_state = fields.Selection(
        [('pending', 'Pending Delivery'), ('received', 'Received'), ('needs_review', 'Needs Review')],
        readonly=True, copy=False, index=True,
    )
    _ref_unique = models.Constraint('UNIQUE(reference)', 'Duplicate cashier entry.')
    _serial_unique = models.UniqueIndex('(origin_uuid, store_id, entry_serial) WHERE entry_serial > 0')
    _sale_unique = models.UniqueIndex("(sale_id) WHERE entry_type = 'payment'")
    _refund_unique = models.UniqueIndex("(return_id) WHERE entry_type = 'refund'")
    _shift_unique = models.UniqueIndex("(origin_uuid, store_id, shift_serial) WHERE entry_type = 'handover'")

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([dict(vals, sync_state=False) for vals in vals_list])

    def write(self, vals):
        if 'sync_state' in vals or self.filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().write(vals)

    def _acknowledge(self, handover):
        # Link entries at local close, including shifts spanning an origin change.
        if any(
            h.handover_id
            or h.store_id != handover.store_id
            or h.shift_serial != handover.shift_serial
            or h.entry_serial > handover.cutoff_entry_serial
            or h.state != 'posted'
            or h.entry_type == 'handover'
            for h in self
        ):
            raise ValidationError(_('Invalid handover membership.'))
        return super().write({'handover_id': handover.id})

    def _record_delivery(self, state):
        self.ensure_one()
        if self.delivery_state == 'pending' and state in ('received', 'needs_review'):
            return self._write_transport_metadata({'delivery_state': state})

    def _transport_metadata_fields(self):
        return {'delivery_state', 'sync_state'}

    def _write_transport_metadata(self, vals):
        if not self.env.su or set(vals) - self._transport_metadata_fields() or any(h.state != 'posted' for h in self):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_journal(self):
        raise ValidationError(_('Journal entries cannot be deleted.'))


class Line(models.Model):
    _name = 'ab_sales_cashier_line'
    _description = 'Cashier Journal Line'
    _order = 'header_id, sequence, id'
    header_id = fields.Many2one('ab_sales_cashier_header', required=True, ondelete='restrict', index=True)
    sequence = fields.Integer(default=10)
    account_id = fields.Many2one('ab_sales_cashier_account', required=True, ondelete='restrict', index=True)
    line_type = fields.Selection(
        [
            ('opening', 'Opening'),
            ('payment', 'Payment'),
            ('refund', 'Refund'),
            ('variance', 'Variance'),
            ('transfer', 'Transfer'),
        ],
        required=True,
    )
    amount = fields.Float(required=True, digits=(18, 3))
    pair_reference = fields.Char()
    payment_date = fields.Datetime(related='header_id.payment_date', store=True)
    store_id = fields.Many2one(related='header_id.store_id', store=True, index=True)
    shift_serial = fields.Integer(related='header_id.shift_serial', store=True)
    handover_id = fields.Many2one(related='header_id.handover_id', store=True, index=True)
    handover_employee_id = fields.Many2one(
        'ab_hr_employee', string='Shift Handed Over By',
        compute='_compute_handover_employee_id', compute_sudo=False,
    )
    notes = fields.Char()

    @api.depends('header_id.entry_type', 'header_id.employee_id', 'handover_id.employee_id')
    def _compute_handover_employee_id(self):
        for line in self:
            handover = line.header_id if line.header_id.entry_type == 'handover' else line.handover_id
            line.handover_employee_id = handover.employee_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            amount(vals.get('amount', 0))
        if (
            self.env['ab_sales_cashier_header']
            .browse({v['header_id'] for v in vals_list})
            .filtered(lambda h: h.state == 'posted')
        ):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'header_id' in vals or self.header_id.filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        if 'amount' in vals:
            amount(vals['amount'])
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_posted(self):
        if self.header_id.filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
