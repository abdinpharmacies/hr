from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_sales.models.received_documents import _RECEIVING
from odoo.addons.ab_sales.models.sales_metadata import sales_metadata

from .journal import amount


_JOURNAL_FIELDS = {
    'schema', 'origin', 'store', 'reference', 'res_id', 'db_serial', 'entry_type', 'entry_serial', 'shift_serial',
    'employee', 'operator', 'payment_date', 'posted_at', 'settlement', 'previous', 'cutoff', 'notes', 'lines',
}
_JOURNAL_LINE_FIELDS = {'reference', 'res_id', 'account', 'sequence', 'kind', 'amount', 'pair', 'notes'}


def _reference(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError
    return value


def _integer(value, minimum=1):
    if type(value) is not int or not minimum <= value < 2**31:
        raise ValueError
    return value


def _snapshot(body):
    payload = json.dumps({k: v for k, v in body.items() if k not in ('origin', 'store')},
                         sort_keys=True, allow_nan=False, ensure_ascii=True, indent=2)
    return payload, sha256(payload.encode()).hexdigest()


class Store(models.Model):
    _inherit = 'ab_store'

    cashier_mirror_revision = fields.Integer(string='Cashier Mirror Revision', groups='base.group_system', copy=False)

    def _lock_cashier_mirror(self):
        self.ensure_one()
        self.lock_for_update(allow_referencing=True)
        self.cashier_mirror_revision += 1


class CashierAccount(models.Model):
    _inherit = 'ab_sales_cashier_account'

    def _posted_balances(self, store, cutoff=None, replica=None):
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('header_id.state', '=', 'posted')
        domain &= fields.Domain('line_type', '!=', 'handover_total') & fields.Domain('account_id', 'in', self.ids)
        if cutoff is not None:
            domain &= fields.Domain('header_id.entry_serial', '<=', cutoff)
        if replica:
            domain &= fields.Domain('header_id.mirror_replica_id', '=', replica.id)
        grouped = self.env['ab_sales_cashier_line']._read_group(domain, ['account_id'], ['amount:sum'])
        totals = {account: Decimal(0) for account in self}
        totals.update((account, amount(round(total, 2))) for account, total in grouped)
        return totals


class CashierEntry(models.Model):
    _inherit = 'ab_sales_cashier_header'

    mirror_replica_id = fields.Many2one('ab_replica_db', string='Journal Branch', ondelete='restrict', readonly=True,
                                        copy=False, groups='base.group_system')
    mirror_fingerprint = fields.Char(string='Journal Fingerprint', readonly=True, copy=False, groups='base.group_system')
    mirror_operator = fields.Char(string='Branch Operator', readonly=True, copy=False, groups='base.group_system')
    res_id = fields.Integer(string='Branch Record ID', readonly=True, copy=False)
    db_serial = fields.Integer(string='Branch Database Serial', readonly=True, copy=False)
    _branch_record_unique = models.UniqueIndex('(db_serial, res_id) WHERE res_id > 0')
    _mirror_serial_unique = models.UniqueIndex(
        '(mirror_replica_id, store_id, entry_serial) WHERE mirror_replica_id IS NOT NULL',
    )

    @api.model
    def _receive_journal_entry(self, binding, store, body):
        if not self.env.su or not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        record_sync = body.get('schema') == 'journal-entry-2'
        if body.get('schema') not in ('journal-entry-1', 'journal-entry-2'):
            raise ValueError
        if record_sync and (_integer(body.get('db_serial')) != binding.replica_id.db_serial
                            or body.get('entry_type') not in ('payment', 'refund') or 'res_id' not in body):
            raise ValueError
        ref = _reference(body['reference'])
        serial, shift = _integer(body['entry_serial']), _integer(body['shift_serial'])
        received = dict(state='received', reference=ref, shift_serial=shift)
        _payload, digest = _snapshot(body)
        store = store.sudo()
        store._lock_cashier_mirror()
        current = self.search(fields.Domain('reference', '=', ref), limit=1)
        if current.mirror_replica_id:
            if current.mirror_replica_id != binding.replica_id or current.store_id != store or current.mirror_fingerprint != digest:
                raise AccessError('conflicting journal entry')
            return received
        if self.search_count(self._mirrored_entries(binding.replica_id, store)
                             & fields.Domain('entry_serial', '=', serial), limit=1):
            raise AccessError('conflicting journal sequence')
        kind = body['entry_type']
        if kind not in ('opening', 'payment', 'refund', 'handover'):
            raise ValueError
        date = fields.Datetime.to_datetime(body['payment_date'])
        posted = fields.Datetime.to_datetime(body['posted_at'])
        if not date or not posted:
            raise ValueError
        employee = self.env['ab_hr_employee'].with_context(active_test=False)
        if body['employee']:
            employee = employee.search(fields.Domain('accid', '=', body['employee']), limit=2)
            if len(employee) != 1:
                raise ValueError
        elif kind != 'opening':
            raise ValueError
        cutoff = _integer(body['cutoff'], minimum=0)
        previous = body['previous']
        if kind == 'handover':
            if serial != cutoff + 1 or (previous != 'initial' and not _reference(previous)):
                raise ValueError
            if self.search_count(fields.Domain('entry_type', '=', 'handover') & fields.Domain('store_id', '=', store.id)
                                 & fields.Domain('shift_serial', '=', shift) & fields.Domain('id', '!=', current.id), limit=1):
                raise AccessError('conflicting handover')
        elif cutoff or previous:
            raise ValueError
        source_id = _integer(body['res_id']) if 'res_id' in body else 0
        lines = self._mirrored_line_values(store, kind, body['lines'], require_source_id=bool(source_id))
        sale = refund = False
        if kind in ('payment', 'refund'):
            if record_sync:
                document_kind = 'return' if kind == 'refund' else 'sale'
                doc = self.env['ab_sales_sync_request']._record_sync_document(
                    binding.replica_id, store, document_kind, _integer(body['settlement']),
                )
                if doc and (doc.receipt_id.snapshot.get('schema') != 'branch-record-1' or doc.status != 'pending'):
                    raise ValueError
            else:
                doc = self._mirrored_document(binding, store, kind, _reference(body['settlement']))
            if not doc:
                return dict(received, state='waiting_document')
            if sum(amount(row['amount']) for row in lines) != amount(doc.amount) * (-1 if kind == 'refund' else 1):
                raise ValueError
            sale, refund = (doc.sale_id.id, doc.id) if kind == 'refund' else (doc.id, False)
        elif body['settlement']:
            raise ValueError
        mirror = dict(mirror_replica_id=binding.replica_id.id, mirror_fingerprint=digest,
                      mirror_operator=body['operator'] or False, res_id=source_id,
                      db_serial=binding.replica_id.db_serial, json_metadata=sales_metadata(body, _JOURNAL_FIELDS))
        if current:
            if (kind != 'handover' or current.origin_uuid != binding.origin or current.store_id != store
                    or current.entry_serial != serial or current.shift_serial != shift or current.payment_date != date
                    or current.employee_id != employee or current.cutoff_entry_serial != cutoff
                    or current.previous_handover_ref != previous):
                raise AccessError('conflicting legacy handover')
            current._attach_mirrored_summary_detail(mirror, lines)
        else:
            current = self.create(dict(
                mirror, reference=ref, origin_uuid=binding.origin, store_id=store.id, entry_serial=serial,
                shift_serial=shift, entry_type=kind, employee_id=employee.id, posted_by=binding.user_id.id,
                payment_date=date, sale_id=sale, return_id=refund, previous_handover_ref=previous,
                cutoff_entry_serial=cutoff, notes=body['notes'] or False,
                line_ids=[fields.Command.create(row) for row in lines],
            ))
            current.write(dict(state='posted', posted_at=posted))
        if record_sync:
            doc.with_context(_sales_receiver=_RECEIVING).write({'status': 'saved'})
        self.env['ab_cashier_close_report']._finish_journal_closes(binding.replica_id, store, current)
        return received

    @api.model
    def _mirrored_entries(self, replica, store):
        return (fields.Domain('mirror_replica_id', '=', replica.id) & fields.Domain('store_id', '=', store.id)
                & fields.Domain('state', '=', 'posted'))

    @api.model
    def _mirrored_document(self, binding, store, kind, token):
        Request = self.env['ab_sales_sync_request']
        scope = fields.Domain('replica_id', '=', binding.replica_id.id)
        event = Request.search(scope & fields.Domain('request_id', '=', token), limit=1)
        if not event or not event.result:
            return False
        if event.snapshot.get('kind') != kind or event.snapshot.get('store') != store.code:
            raise AccessError('settlement outside journal scope')
        parent = Request.search(scope & fields.Domain('request_id', '=', _reference(event.snapshot['parent'])), limit=1)
        model = 'ab_sales_return_header' if kind == 'refund' else 'ab_sales_header'
        doc = self.env[model].search(fields.Domain('receipt_id', '=', parent.id) & fields.Domain('store_id', '=', store.id), limit=1)
        if not doc or doc.status != 'saved':
            raise ValueError
        return doc

    @api.model
    def _mirrored_line_values(self, store, kind, rows, require_source_id=False):
        if not isinstance(rows, list) or len(rows) > 500 or (not rows and kind != 'handover'):
            raise ValueError
        refs = {_reference(row['account']) for row in rows}
        Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
        accounts = Account.search(Account._store_domain(store) & fields.Domain('reference', 'in', list(refs)))
        if len(refs) != len(accounts):
            raise AccessError('account outside store')
        by_ref = {account.reference: account for account in accounts}
        lines, pairs, seen, source_ids = [], defaultdict(list), set(), set()
        for row in rows:
            ref, value = _reference(row['reference']), amount(row['amount'])
            account, line_type = by_ref[row['account']], row['kind']
            if ref in seen or line_type not in (('transfer', 'variance') if kind == 'handover' else (kind,)):
                raise ValueError
            seen.add(ref)
            if kind in ('payment', 'refund') and account.account_type not in ('cash', 'wallet'):
                raise ValueError
            if (kind == 'payment' and value <= 0) or (kind == 'refund' and value >= 0):
                raise ValueError
            pair = row['pair']
            if line_type == 'transfer':
                pairs[_reference(pair)].append((account, value))
            elif pair:
                raise ValueError
            if require_source_id != ('res_id' in row):
                raise ValueError
            source_id = _integer(row['res_id']) if require_source_id else 0
            if source_id and source_id in source_ids:
                raise ValueError
            source_ids.add(source_id)
            lines.append(dict(source_reference=ref, account_id=account.id, sequence=_integer(row['sequence'], minimum=0),
                              line_type=line_type, amount=value, pair_reference=pair or False, notes=row['notes'] or False,
                              res_id=source_id, json_metadata=sales_metadata(row, _JOURNAL_LINE_FIELDS)))
        for pair in pairs.values():
            if len(pair) != 2:
                raise ValueError
            (source, debit), (target, credit) = sorted(pair, key=lambda side: side[1])
            if debit >= 0 or debit != -credit or source.account_type not in ('cash', 'wallet') or target.account_type != 'treasury':
                raise ValueError
        return lines


class CashierLine(models.Model):
    _inherit = 'ab_sales_cashier_line'

    source_reference = fields.Char(string='Journal Line Reference', readonly=True, copy=False, groups='base.group_system')
    res_id = fields.Integer(string='Branch Record ID', readonly=True, copy=False)
    db_serial = fields.Integer(string='Branch Database Serial', related='header_id.db_serial', store=True, readonly=True)
    _branch_record_unique = models.UniqueIndex('(db_serial, res_id) WHERE res_id > 0')
    _mirror_line_unique = models.Constraint('UNIQUE(header_id, source_reference)', 'Duplicate journal line reference.')


class CashierCloseReport(models.Model):
    _inherit = 'ab_cashier_close_report'

    journal_serial = fields.Integer(string='Close Journal Entry', readonly=True, index=True)
    journal_reconciliation = fields.Text(string='Reconciliation', readonly=True)

    @api.model
    def _receive_journal_close(self, binding, store, body):
        if not self.env.su or not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        reference = _reference(body['reference'])
        serial, cutoff, shift = _integer(body['entry_serial']), _integer(body['cutoff'], 0), _integer(body['shift_serial'])
        if serial != cutoff + 1 or (body['cutoff_reference'] and (not cutoff or not _reference(body['cutoff_reference']))):
            raise ValueError
        payload, digest = _snapshot(body)
        store = store.sudo()
        store._lock_cashier_mirror()
        scope = (fields.Domain('reference', '=', reference) & fields.Domain('replica_id', '=', binding.replica_id.id)
                 & fields.Domain('store_id', '=', store.id) & fields.Domain('journal_serial', '>', 0))
        report = self.search(scope & fields.Domain('fingerprint', '=', digest), limit=1)
        if not report:
            conflict = bool(self.search_count(scope, limit=1))
            report = self.create(dict(
                reference=reference, replica_id=binding.replica_id.id, store_id=store.id, payload=payload,
                fingerprint=digest, journal_serial=serial, state='needs_review' if conflict else 'waiting_journal',
                review_reason='conflict' if conflict else False,
            ))
        if report.state == 'waiting_journal':
            report._try_journal_reconciliation()
        return dict(state=report.state, reference=reference, shift_serial=shift)

    @api.model
    def _finish_journal_closes(self, replica, store, entry):
        pending = fields.Domain('state', '=', 'waiting_journal')
        if entry.entry_type == 'handover':
            # Counts can be reconciled before the close's own transfer lines arrive.
            # Check those lines and link memberships when that entry does arrive.
            pending |= fields.Domain('journal_serial', '=', entry.entry_serial) & fields.Domain('review_reason', '!=', 'conflict')
        self.search(fields.Domain('replica_id', '=', replica.id) & fields.Domain('store_id', '=', store.id)
                    & pending)._try_journal_reconciliation()

    def _try_journal_reconciliation(self):
        Header = self.env['ab_sales_cashier_header']
        for report in self:
            body = json.loads(report.payload)
            cutoff = body['cutoff']
            domain = Header._mirrored_entries(report.replica_id, report.store_id)
            # A highest-seen number is not a watermark: every serial must be present.
            seen = Header.search_count(domain & fields.Domain('entry_serial', '<=', cutoff)) if cutoff else 0
            if seen != cutoff:
                continue
            last = Header.search(domain & fields.Domain('entry_serial', '=', cutoff), limit=1) if cutoff else Header.browse()
            close = Header.search(domain & fields.Domain('entry_serial', '=', report.journal_serial), limit=1)
            invalid_close = close and (
                close.reference != report.reference or close.entry_type != 'handover'
                or close.shift_serial != body['shift_serial'] or close.cutoff_entry_serial != cutoff
                or close.previous_handover_ref != body['previous'] or close.employee_id.accid != body['employee']
            )
            if invalid_close or (last.reference or False) != body['cutoff_reference']:
                report.write(dict(state='needs_review', review_reason='journal'))
                continue
            try:
                reconciliation, issues = report._compare_journal_counts(body, close)
            except (TypeError, KeyError, ValueError, AttributeError, ValidationError):
                report.write(dict(state='needs_review', review_reason='journal'))
                continue
            report.write(dict(
                state='needs_review' if issues else 'received', review_reason='declared' if issues else False,
                journal_reconciliation=json.dumps(reconciliation, indent=2, ensure_ascii=False),
            ))
            if close:
                members = Header.search(domain & fields.Domain('shift_serial', '=', close.shift_serial)
                                        & fields.Domain('entry_serial', '<=', cutoff) & fields.Domain('handover_id', '=', False)
                                        & fields.Domain('entry_type', '!=', 'handover'))
                members._acknowledge(close)

    def _compare_journal_counts(self, body, close):
        self.ensure_one()
        declarations = body['declarations']
        if not isinstance(declarations, dict):
            raise ValueError
        Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
        accounts = Account.search(Account._store_domain(self.store_id))
        wallets = {account.reference: account for account in accounts if account.account_type in ('cash', 'wallet')}
        relays = {account.reference for account in accounts if account.account_type == 'treasury'}
        if set(declarations) - set(wallets):
            raise ValueError
        balances = accounts._posted_balances(self.store_id, body['cutoff'], self.replica_id)
        required = {ref for ref, account in wallets.items() if balances[account] or ref in declarations}
        results, issues = {}, bool(body['branch_issues'])
        expected_transfers = defaultdict(Decimal)
        posted_transfers = defaultdict(Decimal)
        pairs = close.line_ids.filtered(lambda line: line.line_type == 'transfer').grouped('pair_reference')
        for pair in pairs.values():
            outgoing = pair.filtered(lambda line: line.amount < 0)
            incoming = pair - outgoing
            posted_transfers[outgoing.account_id.reference, incoming.account_id.reference] += amount(incoming.amount)
        for ref in sorted(required):
            account = wallets[ref]
            row = declarations.get(ref, {})
            expected = balances[account]
            declared = amount(row['amount']) if row.get('amount') not in (None, '') else None
            difference = declared - expected if declared is not None else None
            transfers = row.get('transfers', [])
            if not isinstance(transfers, list):
                raise ValueError
            values = [amount(t['amount']) for t in transfers]
            invalid_transfers = (any(v <= 0 or t['wallet'] not in relays for t, v in zip(transfers, values))
                                 or bool(values and (declared is None or sum(values) > declared)))
            if not invalid_transfers:
                for transfer, value in zip(transfers, values):
                    expected_transfers[ref, transfer['wallet']] += value
            issues = issues or difference != 0 or invalid_transfers or (account.is_cash and declared is not None and declared < 0)
            results[ref] = dict(account=account.name, expected=str(expected),
                                declared=str(declared) if declared is not None else None,
                                difference=str(difference) if difference is not None else None,
                                short=str(max(-difference, 0)) if difference is not None else None,
                                over=str(max(difference, 0)) if difference is not None else None,
                                declared_transfers=str(sum(values, Decimal(0))))
        return results, issues or bool(close and expected_transfers != posted_transfers)
