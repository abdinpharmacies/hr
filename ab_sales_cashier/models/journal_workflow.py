from collections import defaultdict
from decimal import Decimal
import json
from typing import NamedTuple
from uuid import NAMESPACE_URL, uuid4, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_datetime

from .journal import UNRESOLVED_COLLECT_TO_ACCOUNTS, amount


class Drawer(NamedTuple):
    store: models.Model
    previous: models.Model
    origin: str
    reference: str
    shift: int
    cutoff: int


class JournalSettlement(models.Model):
    _inherit = 'ab_sales_cashier_header'

    @api.model
    def _check_drawer_store(self, store):
        store.ensure_one()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or store not in replica.allowed_sales_store_ids:
            raise AccessError(_('Store is not enrolled for this branch.'))

    @api.model
    def _journal_drawer(self, store):
        self._check_drawer_store(store)
        # The stock ledger lock also advances its lock row under repeatable read.
        # All cashiers sharing the drawer must see the same committed shift and serial.
        store._sales_ledger_lock()
        return self._drawer_snapshot(store)

    @api.model
    def _drawer_snapshot(self, store):
        journal = self.sudo().with_context({})
        posted = (fields.Domain('store_id', '=', store.id) & fields.Domain('state', '=', 'posted')
                  & fields.Domain('entry_type', '!=', 'treasury_to_central'))
        latest = journal.search(posted, order='entry_serial desc, id desc', limit=1)
        previous = journal.search(posted & fields.Domain('entry_type', '=', 'handover'),
                                  order='entry_serial desc, id desc', limit=1)
        shift = max(latest.shift_serial or 1, (previous.shift_serial or 0) + 1)
        open_entry = latest.filtered(lambda entry: entry.shift_serial == shift)
        local_origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        origin = open_entry.origin_uuid or local_origin
        reference = str(uuid5(NAMESPACE_URL, f'{local_origin}/cashier/{store.id}/{shift}/{previous.reference or "initial"}'))
        return Drawer(store, previous, origin, reference, shift, latest.entry_serial or 0)

    @api.model
    def _drawer_entry(self, drawer, kind, employee=False, **vals):
        return self.with_context({}).sudo().create(dict(
            vals, origin_uuid=drawer.origin, shift_serial=drawer.shift, store_id=drawer.store.id,
            entry_type=kind, employee_id=employee,
        ))

    def _post_drawer_entry(self, drawer, user_id):
        self.ensure_one()
        self.write(dict(state='posted', entry_serial=drawer.cutoff + 1, posted_by=user_id,
                        posted_at=fields.Datetime.now()))
        self.sudo()._write_transport_metadata({'sync_state': 'queued'})

    def _settle(self, sale, return_header=False):
        store = sale.store_id
        session = self.env['ab_sales_cashier_api']._wallet_session(
            store, self.env.context.get('native_cashier_session_token'),
            document_type='return' if return_header else 'sale',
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
        verified_historical = (
            return_header and getattr(return_header, '_historical_refund_verified', lambda: False)()
        )
        if not ready or not (sale.sales_stock_sale or verified_historical):
            raise ValidationError(_('Only submitted pending native documents can be settled.'))
        if return_header:
            if not return_header.sales_stock_return:
                raise ValidationError(_('This historical return cannot be refunded through the cashier journal.'))
            if return_header.origin_header_id != sale.id or return_header.store_id != store:
                raise ValidationError(_('The refund and original invoice must belong to the same store.'))
            if sale.status != 'saved':
                raise ValidationError(_('The original invoice must be settled before issuing a refund.'))
        accounts = self.env['ab_sales_cashier_account']._operation_wallets(store, bool(return_header))
        drawer = self._journal_drawer(store)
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
        currency = store.company_id.currency_id or self.env.company.currency_id
        due = amount(currency.round(document._posted_sync_amount()))
        if sum(values.values()) != due:
            raise ValidationError(_('Wallet amounts must equal the bill total.'))
        h = self._drawer_entry(
            drawer,
            kind,
            session.employee_id.id,
            **{key: document.id},
            line_ids=[
                fields.Command.create(dict(account_id=k, line_type=kind, amount=-v if return_header else v))
                for k, v in values.items()
            ],
        )
        h._post_drawer_entry(drawer, self.env.uid)
        # A validated journal entry may settle this document, but the cashier
        # must still be unable to edit pending or saved invoices directly.
        document = document.sudo()
        if return_header:
            document._sales_stock_refunded()
        else:
            document._sales_stock_settled()
        return h.id, True


class JournalHandover(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _opening_store(self, store_id):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Handover access denied.'))
        store = self.env['ab_store'].sudo().browse(self._safe_int(store_id, 0)).exists()
        if not store:
            raise ValidationError(_('Select a store first.'))
        return store

    @api.model
    def cashier_opening_accounts(self, store_id):
        store = self._opening_store(store_id)
        journal = self.env['ab_sales_cashier_header']
        journal._check_drawer_store(store)
        accounts = self.env['ab_sales_cashier_account'].sudo()
        domain = accounts._store_domain(store) & fields.Domain('account_type', '!=', 'central')
        return [{'id': account.id, 'name': account.name} for account in accounts.search(domain)]

    @api.model
    def cashier_post_opening(self, store_id, counts, notes=False):
        store = self._opening_store(store_id)
        journal = self.env['ab_sales_cashier_header']
        drawer = journal._journal_drawer(store)
        if drawer.cutoff:
            raise ValidationError(_('Opening balances can only be posted before the first journal entry.'))
        eligible_ids = {a['id'] for a in self.cashier_opening_accounts(store.id)}
        if not isinstance(counts, dict) or not counts or set(counts) - {str(i) for i in eligible_ids}:
            raise ValidationError(_('Enter a verified opening for each selected account.'))
        entry = journal._drawer_entry(drawer, 'opening', notes=self._raw_input(notes), line_ids=[
            fields.Command.create(dict(account_id=int(account), amount=amount(value), line_type='opening'))
            for account, value in counts.items()
        ])
        entry._post_drawer_entry(drawer, self.env.uid)
        return entry.id

    def _balances(self, store):
        groups = (
            self.env['ab_sales_cashier_line']
            .sudo()
            ._read_group(
                fields.Domain('store_id', '=', store.id) & fields.Domain('header_id.state', '=', 'posted'),
                ['account_id'], ['amount:sum']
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
        return (wallets, active.filtered(lambda a: a.account_type == 'treasury'),
                active.filtered(lambda a: a.account_type == 'short_over'))

    def _handover_destinations(self, wallets, relays):
        params = self.env['ir.config_parameter'].sudo()
        unresolved = set(json.loads(params.get_param(UNRESOLVED_COLLECT_TO_ACCOUNTS, '[]')))
        destinations = {}
        for wallet in wallets.with_context(active_test=False):
            configured = wallet.collect_to_ids
            destinations[wallet.reference] = (
                relays & configured if configured or wallet.reference in unresolved else relays
            )
        return destinations

    @api.model
    def cashier_prepare_handover(self, store_id, session_token):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, session_token).employee_id
        drawer = self.env['ab_sales_cashier_header']._journal_drawer(store)
        balances = self._balances(store)
        wallets, relays, _short_over = self._count_accounts(store, balances)
        destinations = self._handover_destinations(wallets, relays)
        return dict(
            reference=drawer.reference, cutoff=str(drawer.cutoff), state='prepared', notes='',
            previous=(drawer.previous.reference
                      if drawer.previous.close_report and drawer.previous.employee_id == emp else False),
            lines=[dict(wallet=w.reference, name=w.name, cash=w.is_cash, amount='', transfers=[],
                        destinations=[dict(wallet=t.reference, name=t.name) for t in destinations[w.reference]],
                        **({'balance': float(balances.get(w, 0))} if w.show_balance_to_cashier else {}))
                   for w in wallets],
            relays=[dict(wallet=r.reference, name=r.name) for r in relays],
            pending_delivery=bool(self._pending_closes(store, limit=1)),
        )

    @staticmethod
    def _raw_input(value):
        return str(value) if type(value) in (int, float, str) else ''

    def _find_handover(self, store, reference):
        return self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', '=', store.id), ('reference', '=', reference), ('entry_type', '=', 'handover'),
        ], limit=1)

    @api.model
    def cashier_stage_handover(self, store_id, session_token, reference, cutoff, declarations, notes=False):
        store = self._coerce_store(store_id=store_id, required=True)
        emp = self._wallet_session(store, session_token).employee_id
        journal = self.env['ab_sales_cashier_header']
        drawer = journal._journal_drawer(store)
        previous_attempt = self._find_handover(store, reference) if isinstance(reference, str) else False
        if previous_attempt and previous_attempt.state == 'posted' and previous_attempt.employee_id == emp:
            return self._journal_result(previous_attempt)
        if reference != drawer.reference:
            raise ValidationError(_('Refresh the drawer before confirming.'))
        data = dict(declarations=declarations, notes=notes, submitted_cutoff=cutoff)
        try:
            if len(json.dumps(data, allow_nan=False)) > 250_000:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            raise ValidationError(_('Invalid wallet allocation.')) from None
        balances = self._balances(store)
        counts, lines = self._handover_values(store, drawer.cutoff, balances, data)
        entry = journal._drawer_entry(drawer, 'handover', emp.id, reference=reference, line_ids=lines)
        return self._seal_close(drawer, entry, data, counts)

    def _handover_values(self, store, cutoff, balances, data):
        if data['submitted_cutoff'] != str(cutoff):
            raise ValidationError(_('Refresh the drawer before confirming.'))
        wallets, relays, short_over = self._count_accounts(store, balances)
        if len(short_over) != 1:
            raise ValidationError(_('Configure exactly one Short/Over account for this store.'))
        declarations = data['declarations']
        if not isinstance(declarations, dict) or set(declarations) - set(wallets.mapped('reference')):
            raise ValidationError(_('Invalid wallet allocation.'))
        if not wallets or len(declarations) != len(wallets):
            raise ValidationError(_('Enter a counted amount for each wallet.'))
        destinations = self._handover_destinations(wallets, relays)
        counts, lines = [], []
        for wallet in wallets:
            row = declarations[wallet.reference]
            if not isinstance(row, dict) or row.get('amount') in ('', None):
                raise ValidationError(_('Enter a counted amount for each wallet.'))
            expected = balances.get(wallet, Decimal(0))
            counted = amount(row['amount'])
            if wallet.is_cash and counted < 0:
                raise ValidationError(_('Invalid wallet allocation.'))
            variance = counted - expected
            if variance:
                lines.extend(self._handover_pair(wallet, short_over, variance, 'variance'))
            transferred = Decimal(0)
            transfers = row.get('transfers', [])
            if not isinstance(transfers, list):
                raise ValidationError(_('Invalid wallet allocation.'))
            treasury_by_ref = {account.reference: account for account in destinations[wallet.reference]}
            for transfer in transfers:
                if not isinstance(transfer, dict) or not isinstance(transfer.get('wallet'), str) or not transfer['wallet']:
                    raise ValidationError(_('Choose a treasury account and enter a positive transfer amount.'))
                if transfer['wallet'] not in treasury_by_ref:
                    raise ValidationError(_('The selected treasury account is no longer available. Choose another account or remove the transfer.'))
                value = amount(transfer.get('amount'))
                if value <= 0:
                    raise ValidationError(_('Choose a treasury account and enter a positive transfer amount.'))
                transferred += value
                lines.extend(self._handover_pair(wallet, treasury_by_ref[transfer['wallet']], -value, 'transfer',
                                                notes=self._raw_input(transfer.get('purpose'))))
            if transferred and transferred > counted:
                raise ValidationError(_('Transfers exceed the declared amount.'))
            counts.append(dict(
                wallet=wallet.reference, name=wallet.name, expected=str(expected), declared=str(counted),
                difference=str(-variance), carry=str(counted - transferred), transferred=str(transferred),
            ))
        return counts, lines

    @staticmethod
    def _handover_pair(wallet, counterpart, delta, kind, notes=''):
        pair_ref = str(uuid4())
        return [fields.Command.create(dict(account_id=account.id, amount=value, line_type=kind,
                                           pair_reference=pair_ref, notes=notes))
                for account, value in ((wallet, delta), (counterpart, -delta))]

    def _seal_close(self, drawer, h, data, counts):
        cutoff = drawer.cutoff
        entries = self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', '=', h.store_id.id), ('state', '=', 'posted'), ('shift_serial', '=', drawer.shift),
            ('entry_serial', '<=', cutoff), ('handover_id', '=', False),
            ('entry_type', 'not in', ('handover', 'treasury_to_central')),
        ])
        h.write(dict(
            notes=self._raw_input(data['notes']), shift_serial=drawer.shift,
            previous_handover_ref=drawer.previous.reference or 'initial', cutoff_entry_serial=cutoff,
            delivery_state='pending',
        ))
        totals = defaultdict(Decimal)
        for line in entries.line_ids | h.line_ids:
            totals[line.account_id.reference] += amount(line.amount)
        previous = drawer.previous
        local_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        h.close_report = dict(
            data, schema='journal-2', counts=counts, issues=[],
            reference=h.reference, previous=h.previous_handover_ref, employee=h.employee_id.accid,
            previous_uuid=local_uuid if previous.state == 'posted' and previous.origin_uuid == local_uuid else False,
            shift_serial=h.shift_serial, entry_serial=cutoff + 1, cutoff=cutoff,
            payment_date=fields.Datetime.to_string(h.payment_date),
            totals={key: str(value) for key, value in totals.items()},
        )
        h._post_drawer_entry(drawer, self.env.uid)
        entries._acknowledge(h)
        return self._journal_result(h)

    def _journal_result(self, h):
        report = h.close_report or {}
        lines = []
        for row in report.get('counts', []):
            values = {
                field: float(row[field]) if row[field] is not None else None
                for field in ('declared', 'expected', 'difference', 'carry')
            }
            transferred = row.get('transferred')
            if transferred is None and row['declared'] is not None and row['carry'] is not None:
                transferred = amount(row['declared']) - amount(row['carry'])
            lines.append(dict(row, **values, transferred=float(transferred or 0)))

        return dict(
            state='closed', reference=h.reference, review=bool(report.get('issues')), delivery=h.delivery_state,
            number=h.shift_serial, store_id=h.store_id.id, store=h.store_id.name, employee=h.employee_id.name,
            closed_at=format_datetime(self.env, h.posted_at or h.payment_date, tz=self.env.context.get('tz')),
            has_transfers=any(row['transferred'] for row in lines), lines=lines,
        )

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
        delivered = {}
        error = False
        # Never hold the drawer/stock ledger lock during the HTTPS call.
        for h in self._pending_closes(store, limit=3):
            try:
                store._record_sync_replica()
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
        return dict(delivered=delivered, pending=bool(self._pending_closes(store, limit=1)), error=error)
