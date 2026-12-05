import hmac
import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .wallet import money


def digest(value, secret):
    # A public hash of a quiet drawer could reveal its blind opening float by enumeration.
    payload = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def require(condition):
    if not condition:
        raise ValidationError(_('Invalid or stale handover. Refresh the drawer and try again.'))


class ReceiptsPending(ValidationError):
    """The enrolled branch has not delivered its paid/refunded document yet."""


class Wallet(models.Model):
    _inherit = 'ab_wallet'

    # Eligibility for reconciling earlier collections survives removal from a store.
    former_store_ids = fields.Many2many(
        'ab_store', 'ab_wallet_former_store_rel', 'wallet_id', 'store_id', readonly=True
    )

    def write(self, vals):
        require('former_store_ids' not in vals)
        if 'cash' in vals and any(w.cash != vals['cash'] for w in self):
            raise ValidationError(_('The cash classification cannot change after a wallet is assigned.'))
        if 'store_ids' in vals:
            all_stores = None
            for wallet in self:
                old_stores = wallet.with_context(active_test=False).store_ids
                parent = super(Wallet, wallet)
                parent.write(vals)
                if not old_stores and wallet.with_context(active_test=False).store_ids:
                    # A formerly global wallet may have outstanding offline collections.
                    # Preserve the stores that existed at restriction time, not future stores.
                    if all_stores is None:
                        all_stores = self.env['ab_store'].sudo().with_context(active_test=False).search([])
                    old_stores = all_stores
                if old_stores:
                    parent.write({'former_store_ids': [fields.Command.link(s.id) for s in old_stores]})
            return True
        return super().write(vals)

    def _catalog(self):
        return [
            dict(
                reference=w.reference,
                name=w.name,
                cash=w.cash,
                allow_collection=w.allow_collection,
                allow_return=w.allow_return,
                is_relay_account=w.is_relay_account,
                show_balance_to_cashier=w.show_balance_to_cashier,
                sequence=w.sequence,
            )
            for w in self
        ]


class ShiftHeader(models.Model):
    _name = 'ab_sales_shift_header'
    _description = 'Cashier Handover'
    _rec_name = 'reference'
    _order = 'id desc'

    reference = fields.Char(required=True, readonly=True)
    previous_ref = fields.Char(required=True, readonly=True)
    origin = fields.Char(required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True)
    currency_id = fields.Many2one('res.currency', required=True)
    employee_id = fields.Many2one('ab_hr_employee', required=True, ondelete='restrict')
    state = fields.Selection(
        [('prepared', 'Prepared'), ('closed', 'Confirmed')], required=True, default='prepared'
    )
    opened_at = fields.Datetime(required=True)
    confirmed_at = fields.Datetime()
    cutoff = fields.Char(readonly=True)
    snapshot = fields.Json(readonly=True, groups='base.group_system')
    line_ids = fields.One2many('ab_sales_shift_line', 'shift_header_id')
    receipt_ids = fields.One2many('ab_cashier_payment_receipt', 'shift_header_id', string='Branch Payments')
    bill_count = fields.Integer(readonly=True)
    _ref_unique = models.Constraint('UNIQUE(reference)', 'Handover reference already exists.')
    _successor_unique = models.Constraint(
        'UNIQUE(store_id, previous_ref)', 'The drawer already has a following handover.'
    )

    def _dispatch(self, binding, store, action, body):
        Wallet = self.env['ab_wallet']
        eligible = fields.Domain('store_ids', '=', False) | fields.Domain('store_ids', 'in', store.ids)
        available = Wallet.search(eligible)
        require(binding.replica_id.receive_branch_sales)
        if action == 'wallets':
            return {'wallets': available._catalog()}
        key = str(UUID(body['reference']))
        emp = (
            self.env['ab_hr_employee'].search(fields.Domain('accid', '=', body['employee']), limit=2)
            if body.get('employee')
            else False
        )
        require(emp and len(emp) == 1 and emp.active)
        store.lock_for_update(allow_referencing=True)
        shift = self.search(fields.Domain('reference', '=', key), limit=1)
        if shift and (
            shift.origin != binding.origin
            or shift.store_id != store
            or shift.employee_id != emp
            or shift.company_id != self.env.company
        ):
            raise AccessError(_('Handover access denied.'))
        if shift and shift.state == 'closed':
            return shift._result()
        if action == 'status':
            return {'state': 'prepared' if shift else 'missing'}
        currency = self.env.company.currency_id
        require(body['currency'] == currency.name)
        previous = self.search(
            fields.Domain('store_id', '=', store.id) & fields.Domain('state', '=', 'closed'), limit=1
        )
        require(body['previous'] == (previous.reference or 'initial'))
        require(
            not previous
            or (
                previous.origin == binding.origin
                and previous.currency_id == currency
                and previous.company_id == self.env.company
            )
        )
        opening = {
            l.wallet_id.reference: Decimal(str(l.carry_amount)) for l in previous.line_ids if l.carry_amount
        }
        known = Wallet.with_context(active_test=False).search(
            eligible | fields.Domain('former_store_ids', 'in', store.ids)
        )
        wallets = {w.reference: w for w in known}
        gross, refunds = defaultdict(Decimal), defaultdict(Decimal)
        counts, refund_counts = defaultdict(set), defaultdict(set)
        ids, pairs, documents = set(), set(), {}
        events = body['events']
        require(isinstance(events, list) and len(events) <= 15000)
        for e in events:
            uid, kind, doc, ref = str(UUID(e['key'])), e['kind'], e['document'], e['wallet']
            require(
                uid == e['key']
                and uid not in ids
                and ref in wallets
                and kind in ('payment', 'refund')
                and type(doc) is int
                and doc > 0
            )
            ids.add(uid)
            require((kind, doc, ref) not in pairs)
            pairs.add((kind, doc, ref))
            amount, due = money(e['amount'], currency), money(e['due'], currency)
            require((amount > 0 if kind == 'payment' else amount < 0) and due > 0)
            total, expected = documents.get((kind, doc), (0, due))
            require(due == expected)
            documents[(kind, doc)] = (total + abs(amount), due)
            (gross if kind == 'payment' else refunds)[ref] += abs(amount)
            (counts if kind == 'payment' else refund_counts)[ref].add(doc)
        require(all(a == b for a, b in documents.values()))
        # Independent evidence from the authenticated branch-sales receiver. A return
        # may arrive before its refund: only final, same-origin documents qualify.
        for kind, model in [('payment', 'ab_sales_header'), ('refund', 'ab_sales_return_header')]:
            ids = [doc for k, doc in documents if k == kind]
            require(
                not self.env['ab_cashier_payment_receipt'].search_count(
                    fields.Domain('origin', '=', binding.origin)
                    & fields.Domain('kind', '=', kind)
                    & fields.Domain('document', 'in', ids),
                    limit=1,
                )
            )
            received = self.env[model].search(
                fields.Domain('replica_id', '=', binding.replica_id.id)
                & fields.Domain('store_id', '=', store.id)
                & fields.Domain('source_document', 'in', ids)
                & fields.Domain('receipt_id.binding_id', '=', binding.id)
                & fields.Domain('status', '=', 'saved')
            )
            if set(received.mapped('source_document')) != set(ids):
                raise ReceiptsPending('receipts_pending')
            require(len(received) == len(ids))
            for record in received:
                require(
                    money(currency.round(abs(record.amount)), currency)
                    == documents[kind, record.source_document][1]
                )
        keys = (
            set(opening)
            | set(gross)
            | set(refunds)
            | {w.reference for w in available if w.allow_collection or w.allow_return}
        )
        require(keys and keys <= wallets.keys())
        rows = []
        for ref in sorted(keys):
            w = wallets[ref]
            start = opening.get(ref, Decimal(0))
            rows.append(
                dict(
                    wallet=ref,
                    name=w.name,
                    cash=w.cash,
                    visible=w.show_balance_to_cashier,
                    bills=len(counts[ref]),
                    refunds=len(refund_counts[ref]),
                    opening=str(start),
                    collections=str(gross[ref]),
                    refunded=str(refunds[ref]),
                    expected=str(start + gross[ref] - refunds[ref]),
                )
            )
        relays = [{'wallet': w.reference, 'name': w.name} for w in available if w.is_relay_account]
        snapshot = dict(rows=rows, relays=relays, events=sorted(events, key=lambda e: e['key']))
        cutoff = digest(snapshot, self.env['ir.config_parameter'].sudo().get_param('database.secret'))
        if action == 'prepare':
            if not shift:
                shift = self.create(
                    dict(
                        reference=key,
                        previous_ref=body['previous'],
                        origin=binding.origin,
                        store_id=store.id,
                        company_id=self.env.company.id,
                        currency_id=currency.id,
                        employee_id=emp.id,
                        opened_at=body['opened_at'],
                    )
                )
            shift.write(
                dict(cutoff=cutoff, snapshot=snapshot, bill_count=sum(k[0] == 'payment' for k in documents))
            )
            return shift._result()
        require(action == 'confirm' and shift and shift.cutoff == cutoff == body['cutoff'])
        declarations = body['declarations']
        require(isinstance(declarations, dict) and set(declarations) == keys)
        for row in rows:
            ref = row['wallet']
            d = declarations[ref]
            counted = money(d['amount'], currency)
            require(not row['cash'] or counted >= 0)
            carry = counted if row['cash'] else Decimal(0)
            movements = d.get('transfers', [])
            require(isinstance(movements, list) and len(movements) <= 100)
            moves = []
            for m in movements:
                dest = wallets.get(m['wallet'])
                amount = money(m['amount'], currency)
                purpose = str(m.get('purpose') or '').strip()
                require(
                    row['cash']
                    and dest
                    and dest in available
                    and dest.is_relay_account
                    and dest.reference != ref
                    and amount > 0
                    and 0 < len(purpose) <= 250
                )
                carry -= amount
                moves.append((dest, amount, purpose))
            require(carry >= 0 and (not carry or d.get('carry_to_drawer') is True))
            line = self.env['ab_sales_shift_line'].create(
                dict(
                    shift_header_id=shift.id,
                    wallet_id=wallets[ref].id,
                    wallet_name=row['name'],
                    bill_count=row['bills'],
                    refund_count=row['refunds'],
                    opening_amount=row['opening'],
                    collected_amount=row['collections'],
                    refunded_amount=row['refunded'],
                    expected_amount=row['expected'],
                    declared_amount=counted,
                    difference=counted - Decimal(row['expected']),
                    carry_amount=carry,
                )
            )
            for dest, amount, purpose in moves:
                self.env['ab_sales_wallet_transfer'].create(
                    dict(line_id=line.id, wallet_id=dest.id, amount=amount, purpose=purpose)
                )
        anchors = set()
        receipts = []
        for e in events:
            document = (e['kind'], e['document'])
            receipts.append(
                dict(
                    origin=binding.origin,
                    reference=e['key'],
                    shift_header_id=shift.id,
                    wallet_id=wallets[e['wallet']].id,
                    document=e['document'],
                    kind=e['kind'],
                    amount=e['amount'],
                    document_anchor=document not in anchors,
                )
            )
            anchors.add(document)
        self.env['ab_cashier_payment_receipt'].create(receipts)
        shift.write({'state': 'closed', 'confirmed_at': fields.Datetime.now()})
        return shift._result()

    def _result(self):
        self.ensure_one()
        if self.state == 'closed':
            return {
                'reference': self.reference,
                'state': 'closed',
                'cutoff': self.cutoff,
                'lines': [
                    dict(
                        wallet=l.wallet_id.reference,
                        name=l.wallet_name,
                        expected=l.expected_amount,
                        declared=l.declared_amount,
                        difference=l.difference,
                        carry=l.carry_amount,
                    )
                    for l in self.line_ids
                ],
            }
        # Never send the snapshot or underlying ledger to a cashier.
        return dict(
            reference=self.reference,
            state='prepared',
            cutoff=self.cutoff,
            relays=self.snapshot['relays'],
            lines=[
                dict(
                    wallet=r['wallet'],
                    name=r['name'],
                    bills=r['bills'],
                    refunds=r['refunds'],
                    cash=r['cash'],
                    **({'expected': r['expected']} if r['visible'] else {}),
                )
                for r in self.snapshot['rows']
            ],
        )


class ShiftLine(models.Model):
    _name = 'ab_sales_shift_line'
    _description = 'Wallet Declaration'
    shift_header_id = fields.Many2one('ab_sales_shift_header', required=True, ondelete='restrict', index=True)
    wallet_id = fields.Many2one('ab_wallet', required=True, ondelete='restrict')
    wallet_name = fields.Char(required=True)
    currency_id = fields.Many2one(related='shift_header_id.currency_id')
    bill_count = fields.Integer()
    refund_count = fields.Integer()
    opening_amount = fields.Monetary()
    collected_amount = fields.Monetary()
    refunded_amount = fields.Monetary()
    expected_amount = fields.Monetary()
    declared_amount = fields.Monetary()
    difference = fields.Monetary()
    carry_amount = fields.Monetary()
    _line_unique = models.Constraint('UNIQUE(shift_header_id, wallet_id)', 'Wallet already declared.')


class PaymentReceipt(models.Model):
    _name = 'ab_cashier_payment_receipt'
    _description = 'Branch Payment Membership'
    shift_header_id = fields.Many2one('ab_sales_shift_header', required=True, ondelete='restrict')
    origin = fields.Char(required=True)
    reference = fields.Char(required=True)
    wallet_id = fields.Many2one('ab_wallet', required=True, ondelete='restrict')
    currency_id = fields.Many2one(related='shift_header_id.currency_id')
    document = fields.Integer(required=True)
    document_anchor = fields.Boolean(readonly=True)
    kind = fields.Selection([('payment', 'Payment'), ('refund', 'Refund')], required=True)
    amount = fields.Monetary()
    _receipt_unique = models.Constraint('UNIQUE(origin, reference)', 'Allocation already handed over.')
    _document_wallet_unique = models.Constraint(
        'UNIQUE(origin, kind, document, wallet_id)', 'Document wallet already handed over.'
    )
    _document_once = models.UniqueIndex('(origin, kind, document) WHERE document_anchor')


class RelayTransfer(models.Model):
    _name = 'ab_sales_wallet_transfer'
    _description = 'Treasury Transfer'
    _rec_name = 'purpose'
    line_id = fields.Many2one('ab_sales_shift_line', required=True, ondelete='restrict')
    wallet_id = fields.Many2one('ab_wallet', required=True, ondelete='restrict')
    store_id = fields.Many2one(related='line_id.shift_header_id.store_id', store=True)
    currency_id = fields.Many2one(related='line_id.currency_id')
    purpose = fields.Char(required=True)
    amount = fields.Monetary(required=True)
    received_by = fields.Many2one('res.users', readonly=True)
    received_at = fields.Datetime(readonly=True)
    approval = fields.Selection(
        [('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected')], default='pending'
    )
    reviewed_by = fields.Many2one('res.users', readonly=True)
    reviewed_at = fields.Datetime(readonly=True)
    remaining = fields.Monetary(compute='_compute_remaining')
    disposition_ids = fields.One2many('ab_wallet_disposition', 'transfer_id')
    # Touch the same row on every disposition: concurrent spending must serialize.
    spent = fields.Monetary(readonly=True)

    @api.depends('spent', 'amount')
    def _compute_remaining(self):
        for rec in self:
            rec.remaining = rec.currency_id.round(rec.amount - rec.spent)

    def _authorize(self, group):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('ab_sales_cashier.' + group):
            raise AccessError(_('Treasury authorization required.'))
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()

    def action_receive(self):
        self._authorize('group_treasury_receiver')
        if not self.received_by:
            self.sudo().write(dict(received_by=self.env.uid, received_at=fields.Datetime.now()))

    def _review(self, decision):
        self._authorize('group_treasury_finance')
        require(self.approval == 'pending')
        self.sudo().write(dict(approval=decision, reviewed_by=self.env.uid, reviewed_at=fields.Datetime.now()))

    def action_approve(self):
        self._review('approved')

    def action_reject(self):
        self._review('rejected')

    def action_dispose(self):
        self._authorize('group_treasury_receiver')
        return dict(
            type='ir.actions.act_window',
            res_model='ab_wallet_disposition_wizard',
            view_mode='form',
            target='new',
            context={'default_transfer_id': self.id},
        )


class Disposition(models.Model):
    _name = 'ab_wallet_disposition'
    _description = 'Treasury Disposition'
    transfer_id = fields.Many2one('ab_sales_wallet_transfer', required=True, ondelete='restrict')
    currency_id = fields.Many2one(related='transfer_id.currency_id')
    amount = fields.Monetary(required=True)
    kind = fields.Selection([('deposit', 'Bank Deposit'), ('expense', 'Expense')], required=True)
    reference = fields.Char(required=True)
    bank_account_id = fields.Many2one('res.partner.bank', ondelete='restrict')
    recorded_by = fields.Many2one('res.users', required=True)
    _ref_unique = models.Constraint('UNIQUE(transfer_id, reference)', 'This reference was already recorded.')


class DispositionWizard(models.TransientModel):
    _name = 'ab_wallet_disposition_wizard'
    _description = 'Record Treasury Disposition'
    transfer_id = fields.Many2one('ab_sales_wallet_transfer', required=True, readonly=True)
    currency_id = fields.Many2one(related='transfer_id.currency_id')
    amount = fields.Monetary(required=True)
    kind = fields.Selection([('deposit', 'Bank Deposit'), ('expense', 'Expense')], required=True)
    reference = fields.Char(required=True)

    bank_account_id = fields.Many2one('res.partner.bank', ondelete='restrict')
    bank_partner_id = fields.Many2one(related='transfer_id.line_id.shift_header_id.company_id.partner_id')

    def action_confirm(self):
        self.ensure_one()
        transfer = self.transfer_id
        transfer._authorize('group_treasury_receiver')
        amount = money(self.amount, transfer.currency_id)
        require(
            transfer.received_by
            and (self.kind == 'deposit' or transfer.approval == 'approved')
            and 0 < amount <= money(transfer.remaining, transfer.currency_id)
            and self.reference.strip()
            and self.kind in ('deposit', 'expense')
        )
        if self.kind == 'deposit':
            require(
                self.bank_account_id
                and self.bank_account_id.partner_id == self.bank_partner_id
                and (
                    not self.bank_account_id.currency_id
                    or self.bank_account_id.currency_id == transfer.currency_id
                )
            )
        self.env['ab_wallet_disposition'].sudo().create(
            dict(
                transfer_id=transfer.id,
                amount=amount,
                kind=self.kind,
                reference=self.reference.strip(),
                bank_account_id=self.bank_account_id.id if self.kind == 'deposit' else False,
                recorded_by=self.env.uid,
            )
        )
        transfer.sudo().write({'spent': money(transfer.spent, transfer.currency_id) + amount})
        return {'type': 'ir.actions.act_window_close'}


class TreasuryGatewayPolicy(models.Model):
    _inherit = 'ab_central_sync_policy'

    def _is_api_model(self, name):
        return name not in {
            'ab_wallet',
            'ab_sales_shift_header',
            'ab_sales_shift_line',
            'ab_cashier_payment_receipt',
            'ab_sales_wallet_transfer',
            'ab_wallet_disposition',
        } and super()._is_api_model(name)
