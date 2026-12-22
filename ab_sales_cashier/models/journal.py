"""Cashier subledger. The account and journal schema is shared with Central."""

from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from odoo.addons.ab_sales.models.sales_metadata import is_sales_metadata_remap


_SETTLEMENT_METADATA = '_cashier_settlement'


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


class Header(models.Model):
    _name = 'ab_sales_cashier_header'
    _inherit = 'ab_sales_metadata'
    _description = 'Cashier Journal Entry'
    _rec_name = 'reference'
    _order = 'id desc'

    json_message = fields.Json(string='Import Warnings', readonly=True, copy=False)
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
    sale_id = fields.Integer(compute='_compute_settlement_ids', store=True, aggregator=None)
    return_id = fields.Integer(compute='_compute_settlement_ids', store=True, aggregator=None)
    previous_handover_ref = fields.Char()
    cutoff_entry_serial = fields.Integer()
    handover_id = fields.Many2one('ab_sales_cashier_header', readonly=True, index=True, ondelete='restrict')
    notes = fields.Char()
    line_ids = fields.One2many('ab_sales_cashier_line', 'header_id')
    close_state = fields.Selection([
        ('waiting_journal', 'Waiting for Journal'),
        ('received', 'Received'),
        ('needs_review', 'Needs Review'),
    ], string='Close Status', readonly=True, copy=False, index=True)
    close_report = fields.Json(string='Close Report', readonly=True, copy=False)
    _sales_metadata_protected = frozenset({
        'reference', 'origin_uuid', 'store_id', 'employee_id', 'posted_by', 'entry_serial', 'shift_serial',
        'entry_type', 'state', 'payment_date', 'posted_at', 'sale_id', 'return_id', 'previous_handover_ref',
        'cutoff_entry_serial', 'handover_id', 'notes', 'mirror_replica_id', 'mirror_fingerprint', 'mirror_operator',
        'close_report', 'close_state',
    })
    _ref_unique = models.Constraint('UNIQUE(reference)', 'Duplicate cashier entry.')
    _serial_unique = models.UniqueIndex('(origin_uuid, store_id, entry_serial) WHERE entry_serial > 0')
    _sale_unique = models.UniqueIndex("(sale_id) WHERE entry_type = 'payment' AND sale_id > 0")
    _refund_unique = models.UniqueIndex("(return_id) WHERE entry_type = 'refund' AND return_id > 0")
    _shift_unique = models.UniqueIndex("(origin_uuid, store_id, shift_serial) WHERE entry_type = 'handover'")

    @api.depends('json_metadata')
    def _compute_settlement_ids(self):
        for entry in self:
            document = (entry.json_metadata or {}).get(_SETTLEMENT_METADATA, {})
            entry.sale_id = document.get('sale_id', 0)
            entry.return_id = document.get('return_id', 0)

    def write(self, vals):
        if not is_sales_metadata_remap(self) and self.filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().write(vals)

    def _write_settlement_evidence(self, evidence, warning=False):
        self.ensure_one()
        if not self.env.su or not self.mirror_replica_id or self.entry_type not in ('payment', 'refund'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        metadata = self.json_metadata or {}
        values = {}
        if metadata.get(_SETTLEMENT_METADATA) != evidence:
            values['json_metadata'] = dict(metadata, **{_SETTLEMENT_METADATA: evidence})
        if warning:
            message = self.json_message or {}
            issues = list(message.get('issues', []))
            issue = {'field': 'settlement', 'code': warning}
            if issue not in issues:
                values['json_message'] = dict(message, state='accepted_with_warnings', issues=[*issues, issue])
        if values:
            return super().write(values)
        return True

    def _write_close_report(self, state, report):
        self.ensure_one()
        previous = self.close_report or {}
        if (not self.env.su or self.entry_type != 'handover' or not self.mirror_replica_id
                or (self.state != 'posted' and not previous.get('staged_lines'))):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        if previous.get('fingerprint') and (self.close_state != 'waiting_journal'
                                            or report['fingerprint'] != previous['fingerprint']
                                            or report['payload'] != previous['payload']):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().write({'close_state': state, 'close_report': report})

    def _acknowledge(self, handover):
        # Membership is set after matching a complete close against its journal.
        if any(
            h.handover_id
            or h.store_id != handover.store_id
            or h.origin_uuid != handover.origin_uuid
            or h.shift_serial != handover.shift_serial
            or h.entry_serial > handover.cutoff_entry_serial
            or h.state != 'posted'
            or h.entry_type == 'handover'
            for h in self
        ):
            raise ValidationError(_('Invalid handover membership.'))
        return super().write({'handover_id': handover.id})

    @api.ondelete(at_uninstall=False)
    def _protect_journal(self):
        raise ValidationError(_('Journal entries cannot be deleted.'))


class Line(models.Model):
    _name = 'ab_sales_cashier_line'
    _inherit = 'ab_sales_metadata'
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
    notes = fields.Char()

    _sales_metadata_protected = frozenset({
        'sequence', 'account_id', 'line_type', 'amount', 'pair_reference', 'payment_date', 'store_id',
        'shift_serial', 'handover_id', 'notes', 'source_reference',
    })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            amount(vals.get('amount', 0))
        if self.env['ab_sales_cashier_header'].browse(
            {v['header_id'] for v in vals_list}
        ).filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'header_id' in vals or (not is_sales_metadata_remap(self) and self.header_id.filtered(lambda h: h.state == 'posted')):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
        if 'amount' in vals:
            amount(vals['amount'])
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_posted(self):
        if self.header_id.filtered(lambda h: h.state == 'posted'):
            raise ValidationError(_('Posted journal entries cannot be changed.'))
