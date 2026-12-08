from collections import defaultdict
from decimal import Decimal
import json
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .journal import amount


class Cursor(models.Model):
    _inherit = 'ab_cashier_handover_cursor'

    shift_serial = fields.Integer(default=1, required=True)
    last_entry_serial = fields.Integer()
    pending_handover_id = fields.Many2one('ab_sales_cashier_header', ondelete='restrict')
    previous_handover_ref = fields.Char(default='initial')

    def _journal_cursor(self, store):
        store.ensure_one()
        store._sales_ledger_lock()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or store not in replica.allowed_sales_store_ids:
            raise AccessError(_('Store is not enrolled for this branch.'))
        # Do not let UI-supplied default_* or active_test context populate ledger rows.
        Cursor = self.with_context({}).sudo()
        cursor = Cursor._for_store(store)
        if not cursor:
            cursor = Cursor.create({'store_id': store.id})
        cursor._lock()
        return cursor

    def _entry(self, kind, employee, **vals):
        Journal = self.env['ab_sales_cashier_header'].with_context({}).sudo()
        first = Journal.search([
            ('store_id', '=', self.store_id.id), ('shift_serial', '=', self.shift_serial),
            ('state', '=', 'posted'),
        ], order='entry_serial, id', limit=1)
        return (
            Journal.create(
                dict(
                    origin_uuid=first.origin_uuid or self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                    shift_serial=self.shift_serial,
                    store_id=self.store_id.id,
                    entry_type=kind,
                    employee_id=employee,
                    **vals,
                )
            )
        )

    def _post(self, entry, user_id):
        self.last_entry_serial += 1
        entry.write(
            dict(
                state='posted',
                entry_serial=self.last_entry_serial,
                posted_by=user_id,
                posted_at=fields.Datetime.now(),
            )
        )


class JournalSettlement(models.Model):
    _inherit = 'ab_sales_cashier_header'

    def _settle(self, sale, return_header=False):
        store = sale.store_id
        session = self.env['ab_sales_cashier_api']._wallet_session(
            store, self.env.context.get('native_cashier_session_token'), sale_payment=not return_header,
        )
        document = return_header or sale
        sale.check_access('read')
        document.check_access('read')
        document.lock_for_update(allow_referencing=True)
        document.invalidate_recordset()
        key = 'return_id' if return_header else 'sale_id'
        kind = 'refund' if return_header else 'payment'
        existing = self.sudo().search([(key, '=', document.id), ('entry_type', '=', kind)], limit=1)
        if existing:
            return existing.id, False
        ready = (document._can_settle_return_stock()
                 if return_header else sale._can_settle_sales_stock())
        if not ready or not sale.sales_stock_sale:
            raise ValidationError(_('Only submitted pending native documents can be settled.'))
        if return_header:
            if not return_header.sales_stock_return:
                raise ValidationError(_('This historical return cannot be refunded through the cashier journal.'))
            if return_header.origin_header_id != sale.id or return_header.store_id != store:
                raise ValidationError(_('The refund and original invoice must belong to the same store.'))
            if sale.status != 'saved':
                raise ValidationError(_('The original invoice must be settled before issuing a refund.'))
        accounts = self.env['ab_sales_cashier_account']._operation_wallets(store, bool(return_header))
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        if cursor.pending_handover_id:
            # A legacy close was already confirmed locally but still held the
            # drawer open. Seal it using its original reference, without I/O.
            self.env['ab_sales_cashier_api']._seal_legacy_handover(cursor)
        if cursor.employee_id and cursor.employee_id != session.employee_id:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        rows = self.env.context.get('cashier_allocations')
        if not isinstance(rows, list) or len(rows) > 200:
            raise ValidationError(_('Enter the wallet allocation for this bill.'))
        values = {}
        for row in rows:
            if (
                not isinstance(row, dict)
                or type(row.get('wallet_id')) is not int
                or row['wallet_id'] not in accounts.ids
            ):
                raise ValidationError(_('Invalid wallet allocation.'))
            value = amount(row.get('amount'))
            if value <= 0 or row['wallet_id'] in values:
                raise ValidationError(_('Invalid wallet allocation.'))
            values[row['wallet_id']] = value
        due = amount(document.sudo().sync_json['events'][0]['payload']['amount'])
        if sum(values.values()) != due:
            raise ValidationError(_('Wallet amounts must equal the bill total.'))
        h = cursor._entry(
            kind,
            session.employee_id.id,
            **{key: document.id},
            line_ids=[
                fields.Command.create(dict(account_id=k, line_type=kind, amount=-v if return_header else v))
                for k, v in values.items()
            ],
        )
        cursor._post(h, self.env.uid)
        cursor.employee_id = session.employee_id
        # A validated journal entry may settle this document, but the cashier
        # must still be unable to edit pending or saved invoices directly.
        document = document.sudo()
        if return_header:
            document._sales_stock_refunded()
        else:
            document._sales_stock_settled()
        return h.id, True


class Sale(models.Model):
    _inherit = 'ab_sales_header'

    def action_cancel_sales_stock(self):
        if self.env['ab_sales_cashier_header'].sudo().search_count([('sale_id', 'in', self.ids)], limit=1):
            raise ValidationError(_('A collected invoice cannot be cancelled. Use the return workflow.'))
        return super().action_cancel_sales_stock()


class Wizard(models.Model):
    _name = 'ab_sales_cashier_handover_wizard'
    _description = 'Cashier Handover Record'
    _rec_name = 'store_id'

    header_id = fields.Many2one('ab_sales_cashier_header', readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    employee_id = fields.Many2one(related='header_id.employee_id', store=True)
    shift_serial = fields.Integer(related='header_id.shift_serial', store=True)
    notes = fields.Char()
    line_ids = fields.One2many('ab_sales_cashier_handover_wizard_line', 'wizard_id')
    _header_unique = models.Constraint('UNIQUE(header_id)', 'Duplicate handover record.')

    def write(self, vals):
        if not self.env.su and (self.header_id or 'header_id' in vals):
            raise AccessError(_('Handover access denied.'))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(v.get('header_id') for v in vals_list):
            raise AccessError(_('Handover access denied.'))
        return super().create(vals_list)

    def action_post_opening(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Handover access denied.'))
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(self.store_id)
        if self.header_id or cursor.last_entry_serial or cursor.pending_handover_id or not self.line_ids:
            raise ValidationError(_('Opening balances can only be posted before the first journal entry.'))
        accounts = self.env['ab_sales_cashier_account']
        eligible = accounts.sudo().search(accounts._store_domain(self.store_id))
        rows = self.line_ids
        if (
            len(rows.account_id) != len(rows)
            or rows.account_id - eligible
            or any(r.row_type != 'count' or not r.count_entered for r in rows)
        ):
            raise ValidationError(_('Enter a verified opening for each selected account.'))
        h = cursor._entry(
            'opening',
            False,
            notes=self.notes,
            line_ids=[
                fields.Command.create(
                    dict(account_id=r.account_id.id, amount=amount(r.amount), line_type='opening', notes=r.notes)
                )
                for r in rows
            ],
        )
        cursor._post(h, self.env.uid)
        self.sudo().header_id = h
        return {'type': 'ir.actions.act_window_close'}


class WizardLine(models.Model):
    _name = 'ab_sales_cashier_handover_wizard_line'
    _description = 'Cashier Handover Input'
    wizard_id = fields.Many2one('ab_sales_cashier_handover_wizard', required=True, index=True, ondelete='restrict')
    row_type = fields.Selection([('count', 'Count'), ('transfer', 'Transfer')], required=True, default='count')
    account_id = fields.Many2one('ab_sales_cashier_account', required=True, ondelete='restrict')
    to_account_id = fields.Many2one('ab_sales_cashier_account', ondelete='restrict')
    amount = fields.Float(digits=(18, 3))
    count_entered = fields.Boolean()
    notes = fields.Char()

    @api.model_create_multi
    def create(self, vals_list):
        if (
            not self.env.su
            and self.env['ab_sales_cashier_handover_wizard'].browse([v['wizard_id'] for v in vals_list]).header_id
        ):
            raise AccessError(_('Handover access denied.'))
        for vals in vals_list:
            amount(vals.get('amount', 0))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and ('wizard_id' in vals or self.wizard_id.header_id):
            raise AccessError(_('Handover access denied.'))
        if 'amount' in vals:
            amount(vals['amount'])
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _protect_input(self):
        if not self.env.su and self.wizard_id.header_id:
            raise AccessError(_('Handover access denied.'))


class JournalHandover(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _drawer(self, store_id, token):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, token).employee_id
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        if cursor.employee_id and cursor.employee_id != emp:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        return cursor, emp

    def _balances(self, store):
        groups = (
            self.env['ab_sales_cashier_line']
            .sudo()
            ._read_group(
                fields.Domain('store_id', '=', store.id) & fields.Domain('header_id.state', '=', 'posted')
                & fields.Domain('line_type', '!=', 'handover_total'), ['account_id'], ['amount:sum']
            )
        )
        return {account: amount(round(total, 2)) for account, total in groups}

    def _count_accounts(self, store, balances):
        Account = self.env['ab_sales_cashier_account'].sudo()
        active = Account.with_context(active_test=True).search(Account._store_domain(store))
        wallets = active.filtered(lambda a: a.account_type in ('cash', 'wallet'))
        for account, value in balances.items():
            if value and account.account_type in ('cash', 'wallet'):
                wallets |= account
        return wallets, active.filtered(lambda a: a.account_type == 'treasury')

    @api.model
    def cashier_prepare_handover(self, store_id, session_token):
        cursor, emp = self._drawer(store_id, session_token)
        if cursor.pending_handover_id:
            return self._seal_legacy_handover(cursor)
        balances = self._balances(cursor.store_id)
        wallets, relays = self._count_accounts(cursor.store_id, balances)
        h = self._find_handover(cursor.store_id, cursor.reference)
        draft = (h.close_report or self._legacy_draft(h)) if h.employee_id == emp else {}
        declarations = draft.get('declarations', {})
        if not isinstance(declarations, dict):
            declarations = {}
        rows = []
        for wallet in wallets:
            row = declarations.get(wallet.reference)
            row = row if isinstance(row, dict) else {}
            transfers = row.get('transfers', [])
            rows.append(dict(
                wallet=wallet.reference, name=wallet.name, cash=wallet.is_cash,
                amount=self._raw_input(row.get('amount')),
                transfers=[
                    dict(wallet=self._raw_input(t.get('wallet')), amount=self._raw_input(t.get('amount')),
                         purpose=self._raw_input(t.get('purpose')))
                    for t in transfers if isinstance(t, dict)
                ] if isinstance(transfers, list) else [],
            ))
        # No expected amount is included, including for electronically settled wallets.
        return dict(
            reference=cursor.reference,
            cutoff=str(cursor.last_entry_serial),
            state='prepared',
            notes=self._raw_input(draft.get('notes')),
            previous=(
                cursor.previous_handover_ref
                if cursor.previous_employee_id == emp and cursor.previous_handover_ref != 'initial'
                else False
            ),
            lines=rows,
            relays=[dict(wallet=r.reference, name=r.name) for r in relays],
            pending_delivery=bool(self._pending_closes(cursor.store_id, limit=1)),
        )

    @staticmethod
    def _raw_input(value):
        return str(value) if type(value) in (int, float, str) else ''

    def _find_handover(self, store, reference):
        return self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', '=', store.id), ('reference', '=', reference), ('entry_type', '=', 'handover'),
        ], limit=1)

    def _legacy_draft(self, h):
        wizard = self.env['ab_sales_cashier_handover_wizard'].sudo().search([('header_id', '=', h.id)], limit=1)
        rows = defaultdict(lambda: {'amount': '', 'transfers': []})
        for line in wizard.line_ids:
            row = rows[line.account_id.reference]
            if line.row_type == 'count' and line.count_entered:
                row['amount'] = str(line.amount)
            if line.row_type == 'transfer':
                row['transfers'].append(dict(
                    wallet=line.to_account_id.reference, amount=str(line.amount), purpose=line.notes or '',
                ))
        return dict(declarations=dict(rows), notes=wizard.notes or h.notes or '')

    @api.model
    def cashier_stage_handover(
        self, store_id, session_token, reference, cutoff, declarations, notes=False, draft=False
    ):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, session_token).employee_id
        cursor = self.env['ab_cashier_handover_cursor']._journal_cursor(store)
        h = self._find_handover(store, reference) if isinstance(reference, str) else False
        if h and h.state == 'posted' and h.employee_id == emp:
            return self._journal_result(h)
        if reference != cursor.reference:
            raise ValidationError(_('Refresh the drawer before confirming.'))
        if cursor.employee_id and cursor.employee_id != emp:
            raise AccessError(_('The drawer must be handed over by its current cashier.'))
        if cursor.pending_handover_id:
            return self._seal_legacy_handover(cursor)
        data = dict(declarations=declarations, notes=notes, submitted_cutoff=cutoff)
        try:
            if len(json.dumps(data, allow_nan=False)) > 250_000:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            raise ValidationError(_('Invalid wallet allocation.')) from None
        if not h:
            h = cursor._entry('handover', emp.id, reference=reference)
        h.write(dict(employee_id=emp.id, close_report=data))
        if draft:
            return True
        return self._seal_close(cursor, h, data)

    def _seal_legacy_handover(self, cursor):
        h = cursor.pending_handover_id
        data = self._legacy_draft(h)
        data['legacy_adjustments'] = [
            dict(wallet=line.account_id.reference, amount=str(line.amount), kind=line.line_type)
            for line in h.line_ids
        ]
        return self._seal_close(cursor, h, data, legacy=True)

    def _seal_close(self, cursor, h, data, legacy=False):
        balances = self._balances(cursor.store_id)
        wallets, relays = self._count_accounts(cursor.store_id, balances)
        raw = data['declarations']
        declarations = raw if isinstance(raw, dict) else {}
        issues = set()
        if legacy or cursor.cutoff:
            issues.add('legacy_handover')
        if not legacy and data.get('submitted_cutoff') != str(cursor.last_entry_serial):
            issues.add('changed_cutoff')
        if not isinstance(raw, dict) or set(declarations) - set(wallets.mapped('reference')):
            issues.add('unexpected_wallet')

        by_ref = {r.reference: r for r in relays}
        moves, counts = [], []
        for wallet in wallets:
            row = declarations.get(wallet.reference)
            row = row if isinstance(row, dict) else {}
            expected = balances.get(wallet, Decimal(0))
            declared = None
            if row.get('amount') in ('', None):
                issues.add('missing_count')
            else:
                try:
                    declared = amount(row['amount'])
                except ValidationError:
                    issues.add('invalid_count')
                else:
                    if wallet.is_cash and declared < 0:
                        issues.add('invalid_count')
                    if declared != expected:
                        issues.add('count_difference')
            transferred = Decimal(0)
            transfers = row.get('transfers', [])
            if not isinstance(transfers, list):
                transfers = []
                issues.add('invalid_transfer')
            for t in transfers:
                if not isinstance(t, dict) or not isinstance(t.get('wallet'), str) or t['wallet'] not in by_ref:
                    issues.add('invalid_transfer')
                    continue
                try:
                    value = amount(t.get('amount'))
                except ValidationError:
                    issues.add('invalid_transfer')
                    continue
                if value <= 0:
                    issues.add('invalid_transfer')
                    continue
                transferred += value
                moves.append((wallet, by_ref[t['wallet']], value, self._raw_input(t.get('purpose'))))
            if transferred and (declared is None or transferred > declared):
                issues.add('invalid_transfer')
            counts.append(dict(
                wallet=wallet.reference, name=wallet.name, expected=str(expected),
                declared=str(declared) if declared is not None else None,
                difference=str(expected - declared) if declared is not None else None,
                carry=str(expected), transferred=str(transferred),
            ))
        lines = [fields.Command.clear()]
        if not issues:
            for source, dest, value, note in moves:
                pair_ref = str(uuid4())
                for account, signed in ((source, -value), (dest, value)):
                    lines.append(fields.Command.create(dict(
                        account_id=account.id, amount=signed, line_type='transfer',
                        pair_reference=pair_ref, notes=note,
                    )))
            for count in counts:
                count['carry'] = str(Decimal(count['expected']) - Decimal(count['transferred']))

        cutoff = cursor.last_entry_serial
        entries = self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', '=', h.store_id.id), ('state', '=', 'posted'), ('shift_serial', '=', cursor.shift_serial),
            ('entry_serial', '<=', cutoff), ('handover_id', '=', False), ('entry_type', '!=', 'handover'),
        ])
        h.write(dict(
            notes=self._raw_input(data['notes']), line_ids=lines, shift_serial=cursor.shift_serial,
            previous_handover_ref=cursor.previous_handover_ref, cutoff_entry_serial=cutoff,
            delivery_state='pending',
        ))
        totals = defaultdict(Decimal)
        for line in entries.line_ids | h.line_ids:
            totals[line.account_id.reference] += amount(line.amount)
        previous = self._find_handover(cursor.store_id, h.previous_handover_ref)
        local_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        h.close_report = dict(
            data, schema='journal-2', counts=counts, issues=sorted(issues),
            reference=h.reference, previous=h.previous_handover_ref, employee=h.employee_id.accid,
            previous_uuid=local_uuid if previous.state == 'posted' and previous.origin_uuid == local_uuid else False,
            shift_serial=h.shift_serial, entry_serial=cutoff + 1, cutoff=cutoff,
            payment_date=fields.Datetime.to_string(h.payment_date),
            totals={key: str(value) for key, value in totals.items()},
        )
        cursor._post(h, self.env.uid)
        entries._acknowledge(h)
        cursor.write(
            dict(
                pending_handover_id=False,
                employee_id=False,
                reference=str(uuid4()),
                previous_employee_id=h.employee_id.id,
                previous_handover_ref=h.reference,
                shift_serial=h.shift_serial + 1,
            )
        )
        return self._journal_result(h)

    def _journal_result(self, h):
        if h.close_report:
            report = h.close_report
            return dict(
                state='closed', reference=h.reference, review=bool(report['issues']), delivery=h.delivery_state,
                lines=[
                    dict(row, **{
                        field: float(row[field]) if row[field] is not None else None
                        for field in ('declared', 'expected', 'difference', 'carry')
                    })
                    for row in report['counts']
                ],
            )
        wizard = self.env['ab_sales_cashier_handover_wizard'].sudo().search([('header_id', '=', h.id)])
        variance, transferred = defaultdict(Decimal), defaultdict(Decimal)
        for l in h.line_ids:
            if l.line_type == 'variance':
                variance[l.account_id] += amount(l.amount)
            if l.line_type == 'transfer':
                transferred[l.account_id] += amount(l.amount)
        lines = [
            dict(
                wallet=r.account_id.reference,
                name=r.account_id.name,
                declared=r.amount,
                expected=float(amount(r.amount) - variance[r.account_id]),
                difference=float(-variance[r.account_id]),
                carry=float(amount(r.amount) + transferred[r.account_id]),
            )
            for r in wizard.line_ids
            if r.row_type == 'count'
        ]
        return dict(state='closed', reference=h.reference, lines=lines)

    @api.model
    def cashier_confirm_handover(self, store_id, session_token, reference):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, session_token).employee_id
        h = self._find_handover(store, reference) if isinstance(reference, str) else False
        if not h or h.employee_id != emp or h.state != 'posted':
            raise ValidationError(_('Refresh the drawer before confirming.'))
        return self._journal_result(h)

    def _pending_closes(self, store, limit):
        return self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', '=', store.id), ('entry_type', '=', 'handover'), ('state', '=', 'posted'),
            ('delivery_state', '=', 'pending'),
        ], order='entry_serial, id', limit=limit)

    def _schedule_cashier_close_delivery(self, store):
        return False

    @api.model
    def cashier_retry_handovers(self, store_id, session_token):
        store = self._coerce_store(store_id=store_id, required=True)
        self._wallet_session(store, session_token)
        if self._schedule_cashier_close_delivery(store):
            return dict(delivered={}, pending=bool(self._pending_closes(store, limit=1)), error=False)
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        delivered = {}
        destination = False
        error = False
        # Never hold the drawer/stock ledger lock during the HTTPS call.
        for h in self._pending_closes(store, limit=3):
            try:
                destination = destination or cursor._delivery_destination()
                result = self._central_wallet_request(store, 'confirm', h.close_report)
                state = result.get('state')
                if (
                    state not in ('received', 'needs_review') or result.get('reference') != h.reference
                    or result.get('shift_serial') != h.shift_serial
                ):
                    break
            except UserError as exc:
                error = str(exc)
                break  # Local close is already committed. Leave the original report queued.
            h._record_delivery(state)
            delivered[h.reference] = state
        if delivered and cursor.destination != destination:
            cursor.destination = destination
        return dict(delivered=delivered, pending=bool(self._pending_closes(store, limit=1)), error=error)
