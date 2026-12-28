from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from types import SimpleNamespace
from uuid import UUID

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_sales.models.received_documents import _RECEIVING
from odoo.addons.ab_sales.models.receiver import _invalid, _number
from odoo.addons.ab_sales.models.sales_metadata import sales_metadata, sync_header_values, with_sync_metadata

from .journal import _SETTLEMENT_METADATA, amount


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


def _accounts_by_id(env, store, ids):
    ids = {_integer(account_id) for account_id in ids}
    Account = env['ab_sales_cashier_account'].with_context(active_test=False)
    accounts = Account.search(Account._store_domain(store) & fields.Domain('id', 'in', list(ids)))
    if set(accounts.ids) != ids:
        raise AccessError('account outside store')
    return {account.id: account for account in accounts}


def _snapshot(body):
    payload = json.dumps({k: v for k, v in body.items() if k not in ('origin', 'store')},
                         sort_keys=True, allow_nan=False, ensure_ascii=True, indent=2)
    return payload, sha256(payload.encode()).hexdigest()


def _lock_cashier_journal(store):
    # Use the same row and revision as the sales/stock receiver. Under repeatable
    # read, a competing writer must retry instead of reconciling a stale snapshot.
    store._advance_sales_stock_revision()


def _latest_working_cashier_employee(employees, code):
    matches = employees.search(fields.Domain('accid', '=', code), order='id desc')
    return matches.filtered('is_working')[:1]


class CashierSync(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _branch_sync_handlers(self):
        return {**super()._branch_sync_handlers(), 'cashier.journal': self._sync_cashier_journal,
                'cashier.treasury.transfer': self._sync_treasury_transfer}

    @api.model
    def _branch_sync_optional_fields(self, model_name):
        allowed = super()._branch_sync_optional_fields(model_name)
        return allowed | {'notes'} if model_name == 'ab_sales_cashier_header' else allowed

    @api.model
    def _cashier_sync_binding(self, serial, origin, store, *, write=False):
        replica, stores = self._scope(serial, origin, write=write)
        selected = stores.filtered(lambda candidate: candidate.code == store)
        if len(selected) != 1 or not self.env.user.has_group('ab_sales_cashier.group_handover_transport'):
            raise AccessError('forbidden')
        return SimpleNamespace(replica_id=replica, origin=replica._sales_journal_origin(), user_id=self.env.user), selected

    @api.model
    def _sync_cashier_journal(self, serial, origin, store, payload, optional):
        if payload.get('origin', origin) != origin or payload.get('store', store) != store:
            raise _invalid()
        binding, selected = self._cashier_sync_binding(serial, origin, store)
        body = with_sync_metadata(dict(payload, origin=origin, store=store), optional)
        try:
            with self.env.cr.savepoint():
                return self.env['ab_sales_cashier_header'].sudo()._receive_journal_entry(binding, selected, body)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise _invalid() from None

    @api.model
    def _sync_treasury_transfer(self, serial, origin, store, payload, optional):
        if optional or set(payload) != {'reference', 'treasury', 'central', 'employee', 'amount'}:
            raise _invalid()
        binding, selected = self._cashier_sync_binding(serial, origin, store, write=True)
        if not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        source = destination = None
        try:
            reference = _reference(payload['reference'])
            treasury, central = payload['treasury'], payload['central']
            use_ids = type(treasury) is int or type(central) is int
            value = amount(payload['amount'])
            employee_code = payload['employee']
            if value <= 0 or treasury == central or not isinstance(employee_code, str) or not employee_code:
                raise ValueError
            if use_ids:
                accounts = _accounts_by_id(self.sudo().env, selected, (treasury, central))
                source, destination = accounts[treasury], accounts[central]
                # Keep the historical fingerprint for requests retried after the switch to IDs.
                treasury, central = source.reference, destination.reference
            else:
                _reference(treasury)
                _reference(central)
            fingerprint = _snapshot(dict(payload, treasury=treasury, central=central, amount=f'{value:.2f}'))[1]
        except AccessError:
            return dict(state='invalid_accounts', reference=reference)
        except (ValueError, ValidationError):
            raise _invalid() from None

        selected = selected.sudo()
        _lock_cashier_journal(selected)
        Journal = self.env['ab_sales_cashier_header'].sudo()
        existing = Journal.search(fields.Domain('reference', '=', reference), limit=1)
        if existing:
            if (existing.entry_type != 'treasury_to_central' or existing.state != 'posted'
                    or existing.store_id != selected or existing.origin_uuid != binding.origin
                    or existing.db_serial != serial or existing.mirror_fingerprint != fingerprint):
                raise AccessError('conflicting treasury transfer')
            return dict(state='received', reference=reference, posted_at=fields.Datetime.to_string(existing.posted_at))

        if source is None:
            Account = self.env['ab_sales_cashier_account'].sudo().with_context(active_test=True)
            accounts = Account.search(Account._store_domain(selected)
                                      & fields.Domain('reference', 'in', [treasury, central]))
            source = accounts.filtered(lambda account: account.reference == treasury)
            destination = accounts.filtered(lambda account: account.reference == central)
        if (not source or not destination or not source.active or not destination.active
                or source.account_type != 'treasury' or destination.account_type != 'central'):
            return dict(state='invalid_accounts', reference=reference)
        employee = _latest_working_cashier_employee(self.env['ab_hr_employee'].sudo(), employee_code)
        if not employee:
            raise _invalid()
        if source._posted_balances(selected)[source] < value:
            return dict(state='insufficient', reference=reference)
        now = fields.Datetime.now()
        entry = Journal.create({
            'reference': reference, 'entry_type': 'treasury_to_central', 'shift_serial': 0,
            'store_id': selected.id, 'origin_uuid': binding.origin, 'db_serial': serial,
            'mirror_fingerprint': fingerprint, 'employee_id': employee.id, 'posted_by': binding.user_id.id,
            'payment_date': now,
            'line_ids': [
                fields.Command.create(dict(account_id=source.id, line_type='transfer',
                                           amount=-value, pair_reference=reference)),
                fields.Command.create(dict(account_id=destination.id, line_type='transfer',
                                           amount=value, pair_reference=reference)),
            ],
        })
        entry.write({'state': 'posted', 'posted_at': now})
        return dict(state='received', reference=reference, posted_at=fields.Datetime.to_string(now))


class CashierAccount(models.Model):
    _inherit = 'ab_sales_cashier_account'

    def _posted_balances(self, store, cutoff=None, replica=None):
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('header_id.state', '=', 'posted')
        domain &= fields.Domain('account_id', 'in', self.ids)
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
    _store_shift_unique = models.UniqueIndex("(store_id, shift_serial) WHERE entry_type = 'handover'")
    _mirror_serial_unique = models.UniqueIndex(
        '(mirror_replica_id, store_id, entry_serial) WHERE mirror_replica_id IS NOT NULL',
    )

    @api.model
    def _receive_journal_entry(self, binding, store, body):
        if not self.env.su or not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        kind = body['entry_type']
        schema = body.get('schema')
        record_sync = kind in ('payment', 'refund')
        if record_sync:
            if (schema != 'journal-entry-2' or _integer(body.get('db_serial')) != binding.replica_id.db_serial
                    or 'res_id' not in body):
                raise ValueError
        elif schema != 'journal-entry-1' or kind not in ('opening', 'handover'):
            raise ValueError
        ref = _reference(body['reference'])
        serial, shift = _integer(body['entry_serial']), _integer(body['shift_serial'])
        settlement = _integer(body['settlement']) if record_sync else False
        if not record_sync and body['settlement']:
            raise ValueError
        received = dict(state='received', reference=ref, shift_serial=shift)
        store = store.sudo()
        rows = body['lines']
        accounts_by_id = self._journal_accounts_by_id(store, rows)
        fingerprint_body = body
        if accounts_by_id is not None:
            fingerprint_rows = []
            for row in rows:
                reference = accounts_by_id[row['account']].reference
                metadata = row.get('json_metadata', {})
                if not isinstance(metadata, dict) or 'account_reference' in metadata:
                    raise ValueError
                fingerprint_rows.append(dict(row, account=reference,
                                             json_metadata=dict(metadata, account_reference=reference)))
            fingerprint_body = dict(body, lines=fingerprint_rows)
        _payload, digest = _snapshot(fingerprint_body)
        _lock_cashier_journal(store)
        current = self.search(fields.Domain('reference', '=', ref), limit=1)
        if current:
            if (current.mirror_replica_id != binding.replica_id or current.store_id != store
                    or current.origin_uuid != binding.origin or current.mirror_fingerprint != digest):
                raise AccessError('conflicting journal entry')
            if kind == 'handover' and (current.close_report or {}).get('staged_lines'):
                return received
            linked = current.return_id if kind == 'refund' else current.sale_id
            if current.state == 'posted' and (not record_sync or linked):
                return dict(received, settlement_state='settled') if record_sync else received
            if record_sync and current.state in ('draft', 'posted') and current.line_ids:
                evidence = (current.json_metadata or {}).get(_SETTLEMENT_METADATA, {})
                if not evidence:
                    self._check_settlement_source(binding.replica_id, store, kind, settlement)
                    current._write_settlement_evidence({'source_id': settlement})
                elif evidence.get('source_id') != settlement:
                    raise AccessError('conflicting journal entry')
                if current.state == 'draft':
                    current.write({'state': 'posted'})
                    self._finish_journal_closes(binding.replica_id, store, current.entry_serial)
                return current._link_received_settlement(settlement, received, fingerprint_body)
            raise AccessError('conflicting journal entry')
        if self.search_count(self._mirrored_entries(binding.replica_id, store, posted=False)
                             & fields.Domain('entry_serial', '=', serial), limit=1):
            raise AccessError('conflicting journal sequence')
        date = fields.Datetime.to_datetime(body['payment_date'])
        posted = fields.Datetime.to_datetime(body['posted_at'])
        if not date or not posted:
            raise ValueError
        employee = self.env['ab_hr_employee'].with_context(active_test=False)
        if body['employee']:
            employee = _latest_working_cashier_employee(employee, body['employee'])
            if not employee:
                raise ValueError
        elif kind != 'opening':
            raise ValueError
        cutoff = _integer(body['cutoff'], minimum=0)
        previous = body['previous']
        if kind == 'handover':
            if serial != cutoff + 1 or (previous != 'initial' and not _reference(previous)):
                raise ValueError
            if self.search_count(fields.Domain('entry_type', '=', 'handover') & fields.Domain('store_id', '=', store.id)
                                 & fields.Domain('shift_serial', '=', shift), limit=1):
                raise AccessError('conflicting handover')
        elif cutoff or previous:
            raise ValueError
        source_id = _integer(body['res_id']) if 'res_id' in body else 0
        if kind == 'payment' and rows == []:
            sale = self.env['ab_sales_sync_request']._record_sync_document(
                binding.replica_id, store, 'sale', settlement,
            )
            if not sale:
                return self._review_journal_settlement(
                    binding.replica_id, store, fingerprint_body, received, 'document_not_received',
                )
            snapshot = sale.receipt_id.snapshot or {}
            if (sale.status != 'pending' or sale.amount != 0 or snapshot.get('schema') != 'branch-record-1'
                    or _number(snapshot.get('amount')) != 0 or not store.sales_company_id.currency_id):
                return self._review_journal_settlement(
                    binding.replica_id, store, fingerprint_body, received, 'zero_payment_not_verified',
                )
            # Keep the original journal identity for the sale without moving money.
            lines = []
        else:
            lines = self._mirrored_line_values(store, kind, rows, require_source_id=bool(source_id),
                                               accounts_by_id=accounts_by_id)
        optional = sales_metadata(body, _JOURNAL_FIELDS) or {}
        if _SETTLEMENT_METADATA in optional:
            raise ValueError
        notes = body.get('notes') or False
        if notes and not isinstance(notes, str):
            optional = dict(optional, notes=notes)
            notes = False
        model = self.with_user(binding.user_id)
        allowed = self.env['ab_sales_sync_request']._branch_sync_optional_fields(self._name)
        metadata = sync_header_values(model, store, optional, allowed=allowed)
        if record_sync:
            self._check_settlement_source(binding.replica_id, store, kind, settlement)
            metadata['json_metadata'] = dict(metadata.get('json_metadata') or {},
                                             **{_SETTLEMENT_METADATA: {'source_id': settlement}})
        mirror = dict(metadata, mirror_replica_id=binding.replica_id.id, mirror_fingerprint=digest,
                      mirror_operator=body['operator'] or False, res_id=source_id,
                      db_serial=binding.replica_id.db_serial)
        mirror['notes'] = notes or mirror.get('notes', False)
        current = self.create(dict(
            mirror, reference=ref, origin_uuid=binding.origin, store_id=store.id, entry_serial=serial,
            shift_serial=shift, entry_type=kind, employee_id=employee.id, posted_by=binding.user_id.id,
            payment_date=date, previous_handover_ref=previous,
            cutoff_entry_serial=cutoff, posted_at=posted,
            line_ids=[fields.Command.create(row) for row in lines],
        ))
        current.write({'state': 'posted'})
        self._finish_journal_closes(binding.replica_id, store, current.entry_serial)
        if record_sync:
            return current._link_received_settlement(settlement, received, fingerprint_body)
        return received

    @api.model
    def _check_settlement_source(self, replica, store, kind, source_id):
        # The store revision lock serializes receipt for the same scope.
        # The source ID remains available even before the Central document exists.
        self.flush_model(['json_metadata', 'mirror_replica_id', 'store_id', 'entry_type'])
        self.env.cr.execute("""
            SELECT 1
              FROM ab_sales_cashier_header
             WHERE mirror_replica_id = %s AND store_id = %s AND entry_type = %s
               AND json_metadata -> %s ->> 'source_id' = %s
             LIMIT 1
        """, (replica.id, store.id, kind, _SETTLEMENT_METADATA, str(source_id)))
        if self.env.cr.fetchone():
            raise AccessError('conflicting journal entry')

    def _review_journal_settlement(self, replica, store, body, received, reason):
        payload, _digest = _snapshot(body)
        key = f"review:{store.code}:cashier-journal:{received['reference']}"
        self.env['ab_sales_sync_request']._review_cashier_delivery(
            replica, store, key, 'cashier.journal', json.loads(payload), reason, received,
        )
        return dict(received, settlement_state='needs_review', settlement_reason=reason)

    def _link_received_settlement(self, settlement, received, body):
        self.ensure_one()
        refund = self.entry_type == 'refund'
        doc = self.env['ab_sales_sync_request']._record_sync_document(
            self.mirror_replica_id, self.store_id, 'return' if refund else 'sale', settlement,
        )
        lookup = getattr(self.env['ab_sales_sync_request'], '_historical_return_receipt', None)
        historical = lookup(self.mirror_replica_id, self.store_id, settlement) if refund and not doc and lookup else False
        evidence = {'source_id': settlement}
        if not doc and not historical:
            self._write_settlement_evidence(evidence, warning='document_not_received')
            return self._review_journal_settlement(
                self.mirror_replica_id, self.store_id, body, received, 'document_not_received',
            )
        currency = self.store_id.sales_company_id.currency_id
        try:
            due = historical.snapshot['amount'] if historical else doc.amount
            total = sum(amount(line.amount) for line in self.line_ids) * (-1 if refund else 1)
            matching_amount = bool(currency) and currency.compare_amounts(float(total), float(due)) == 0
        except ValidationError:
            matching_amount = False
        reason = None
        if not matching_amount:
            reason = 'amount_mismatch'
        elif not historical:
            if (doc.receipt_id.snapshot or {}).get('schema') != 'branch-record-1':
                reason = 'unsupported_document'
            elif doc.status != 'pending':
                reason = 'document_not_pending'
        if reason:
            self._write_settlement_evidence(evidence, warning='cashier_settlement_mismatch')
            return self._review_journal_settlement(self.mirror_replica_id, self.store_id, body, received, reason)
        if historical:
            self._write_settlement_evidence(dict(evidence, historical_receipt_id=historical.id))
        else:
            self._write_settlement_evidence(dict(evidence, sale_id=doc.sale_id.id if refund else doc.id,
                                                 return_id=doc.id if refund else 0))
            doc.with_context(_sales_receiver=_RECEIVING).write({'status': 'saved'})
        return dict(received, settlement_state='settled')

    @api.model
    def _mirrored_entries(self, replica, store, *, posted=True):
        scope = fields.Domain('mirror_replica_id', '=', replica.id) & fields.Domain('store_id', '=', store.id)
        return scope & fields.Domain('state', '=', 'posted') if posted else scope

    @api.model
    def _journal_accounts_by_id(self, store, rows):
        if not isinstance(rows, list) or len(rows) > 500 or any(not isinstance(row, dict) for row in rows):
            raise ValueError
        if any(type(row.get('account')) is int for row in rows):
            return _accounts_by_id(self.env, store, [row['account'] for row in rows])
        return None

    @api.model
    def _mirrored_line_values(self, store, kind, rows, require_source_id=False, *, accounts_by_id=None):
        if not isinstance(rows, list) or len(rows) > 500 or (not rows and kind != 'handover'):
            raise ValueError
        accounts_by_key = accounts_by_id
        if accounts_by_key is None:
            refs = {_reference(row['account']) for row in rows}
            Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
            accounts = Account.search(Account._store_domain(store) & fields.Domain('reference', 'in', list(refs)))
            if len(refs) != len(accounts):
                raise AccessError('account outside store')
            accounts_by_key = {account.reference: account for account in accounts}
        lines, seen, source_ids = [], set(), set()
        for row in rows:
            ref, value = _reference(row['reference']), amount(row['amount'])
            account, line_type = accounts_by_key[row['account']], row['kind']
            if ref in seen or line_type not in (('transfer', 'variance') if kind == 'handover' else (kind,)):
                raise ValueError
            seen.add(ref)
            if kind in ('payment', 'refund') and account.account_type not in ('cash', 'wallet'):
                raise ValueError
            if account.account_type == 'central':
                raise ValueError
            if (kind == 'payment' and value <= 0) or (kind == 'refund' and value >= 0):
                raise ValueError
            pair = row['pair']
            if line_type in ('transfer', 'variance'):
                _reference(pair)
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
        if kind == 'handover':
            self._handover_pairs(lines)
        return lines

    @api.model
    def _handover_pairs(self, lines, *, use_ids=False):
        accounts = self.env['ab_sales_cashier_account'].browse({line['account_id'] for line in lines})
        by_id = {account.id: account for account in accounts}
        keys = {account.id: str(account.id) if use_ids else account.reference for account in accounts}
        pairs, transfers, variances = defaultdict(list), defaultdict(Decimal), {}
        for line in lines:
            pairs[_reference(line['pair_reference'])].append(
                (line['line_type'], by_id[line['account_id']], amount(line['amount']))
            )
        for pair in pairs.values():
            if len(pair) != 2:
                raise ValueError
            (kind, outgoing, debit), (other_kind, incoming, credit) = sorted(pair, key=lambda side: side[2])
            if kind != other_kind or debit >= 0 or debit != -credit:
                raise ValueError
            if kind == 'transfer':
                if outgoing.account_type not in ('cash', 'wallet') or incoming.account_type != 'treasury':
                    raise ValueError
                transfers[keys[outgoing.id], keys[incoming.id]] += credit
            elif kind == 'variance':
                if outgoing.account_type == 'short_over':
                    wallet, other, delta = incoming, outgoing, credit
                else:
                    wallet, other, delta = outgoing, incoming, debit
                if (wallet.account_type not in ('cash', 'wallet') or other.account_type != 'short_over'
                        or keys[wallet.id] in variances):
                    raise ValueError
                variances[keys[wallet.id]] = (keys[other.id], delta)
            else:
                raise ValueError
        return transfers, variances

    @api.model
    def _close_fingerprint_body(self, store, body):
        if body['schema'] == 'journal-close-1':
            return body
        account_ids, wallet_ids = set(), {}
        for key, row in body['declarations'].items():
            wallet_id = _integer(int(key))
            if key != str(wallet_id) or not isinstance(row, dict):
                raise ValueError
            wallet_ids[key] = wallet_id
            account_ids.add(wallet_id)
            transfers = row.get('transfers', [])
            if not isinstance(transfers, list):
                raise ValueError
            account_ids.update(_integer(transfer['wallet']) for transfer in transfers)
        accounts = _accounts_by_id(self.env, store, account_ids)
        declarations = {}
        for key, row in body['declarations'].items():
            if 'transfers' in row:
                row = dict(row, transfers=[dict(transfer, wallet=accounts[transfer['wallet']].reference)
                                           for transfer in row['transfers']])
            declarations[accounts[wallet_ids[key]].reference] = row
        return dict(body, schema='journal-close-1', declarations=declarations)

    @api.model
    def _receive_journal_close(self, binding, store, body):
        if not self.env.su or not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        if body.get('schema') not in ('journal-close-1', 'journal-close-2'):
            raise ValueError
        reference = _reference(body['reference'])
        serial, cutoff, shift = _integer(body['entry_serial']), _integer(body['cutoff'], 0), _integer(body['shift_serial'])
        if serial != cutoff + 1 or (body['cutoff_reference'] and (not cutoff or not _reference(body['cutoff_reference']))):
            raise ValueError
        if not isinstance(body['declarations'], dict) or not isinstance(body['branch_issues'], list):
            raise ValueError
        store = store.sudo()
        payload, digest = _snapshot(self._close_fingerprint_body(store, body))
        _lock_cashier_journal(store)
        close = self.search(fields.Domain('reference', '=', reference), limit=1)
        response = dict(state='waiting_journal', reference=reference, shift_serial=shift)
        if not close:
            scope = self._mirrored_entries(binding.replica_id, store, posted=False)
            if self.search_count(scope & fields.Domain('entry_serial', '=', serial), limit=1):
                raise AccessError('conflicting journal close')
            return self._review_handover(binding.replica_id, store, payload, response, 'handover_not_received')
        if (close.mirror_replica_id != binding.replica_id or close.store_id != store
                or close.origin_uuid != binding.origin):
            raise AccessError('conflicting journal close')
        report = close.close_report or {}
        if (close.entry_type != 'handover' or (close.state != 'posted' and not report.get('staged_lines'))
                or close.entry_serial != serial
                or close.shift_serial != shift or close.cutoff_entry_serial != cutoff
                or close.previous_handover_ref != body['previous'] or close.employee_id.accid != body['employee']
                or close.payment_date != fields.Datetime.to_datetime(body['payment_date'])):
            raise ValueError
        if report.get('fingerprint'):
            if report['fingerprint'] != digest:
                raise AccessError('conflicting journal close')
        else:
            report_payload, _digest = _snapshot(body)
            close._write_close_report('waiting_journal', dict(report, fingerprint=digest, payload=json.loads(report_payload)))
        if close.close_state == 'waiting_journal':
            self._finish_journal_closes(binding.replica_id, store, 0)
            if close.close_state == 'waiting_journal':
                return self._review_handover(binding.replica_id, store, payload, response, 'missing_cutoff')
        if close.close_state == 'needs_review':
            reason = (close.close_report or {}).get('review_reason') or 'journal'
            return self._review_handover(binding.replica_id, store, payload, response, reason)
        return dict(response, state=close.close_state)

    def _review_handover(self, replica, store, payload, response, reason):
        accepted = dict(response, state='needs_review')
        key = f"review:{store.code}:cashier-close:{response['reference']}"
        self.env['ab_sales_sync_request']._review_cashier_delivery(
            replica, store, key, 'cashier.confirm', json.loads(payload), reason, accepted,
        )
        return accepted

    @api.model
    def _finish_journal_closes(self, replica, store, entry_serial):
        scope = self._mirrored_entries(replica, store, posted=False) & fields.Domain('close_state', '=', 'waiting_journal')
        self.search(scope & fields.Domain('cutoff_entry_serial', '>=', entry_serial),
                    order='entry_serial, id')._try_journal_reconciliation()

    def _try_journal_reconciliation(self):
        for close in self:
            report = close.close_report
            body = report['payload']
            cutoff = close.cutoff_entry_serial
            scope = self._mirrored_entries(close.mirror_replica_id, close.store_id)
            before = scope & fields.Domain('entry_serial', '>', 0) & fields.Domain('entry_serial', '<=', cutoff)
            last = self.search(before & fields.Domain('entry_serial', '=', cutoff), limit=1)
            # Verify the cutoff itself, then reconcile against posted balances rather than counting serials.
            if cutoff and not last:
                continue
            if (last.reference or False) != body['cutoff_reference']:
                close._write_close_report('needs_review', dict(report, review_reason='journal'))
                continue
            staged = report.get('staged_lines')
            lines = staged or [dict(account_id=line.account_id.id, line_type=line.line_type,
                                    pair_reference=line.pair_reference, amount=line.amount) for line in close.line_ids]
            try:
                reconciliation, issues = close._compare_journal_counts(body, lines)
            except (TypeError, KeyError, ValueError, AttributeError, ValidationError):
                close._write_close_report('needs_review', dict(report, review_reason='journal'))
                continue
            report = dict(report, reconciliation=reconciliation, review_reason='declared' if issues else False)
            if not issues and staged:
                close.write({'line_ids': [fields.Command.create(dict(row, amount=amount(row['amount']))) for row in staged]})
                close.write({'state': 'posted'})
                report.pop('staged_lines')
            close._write_close_report('needs_review' if issues else 'received', report)
            if issues or close.state != 'posted':
                continue
            members = self.search(before & fields.Domain('shift_serial', '=', close.shift_serial)
                                  & fields.Domain('handover_id', '=', False)
                                  & fields.Domain('entry_type', '!=', 'handover'))
            members._acknowledge(close)

    def _compare_journal_counts(self, body, lines):
        self.ensure_one()
        Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
        accounts = Account.search(Account._store_domain(self.store_id))
        balances = accounts._posted_balances(self.store_id, self.cutoff_entry_serial, self.mirror_replica_id)
        return self._reconcile_handover(accounts, balances, body, lines)

    @api.model
    def _reconcile_handover(self, accounts, balances, body, lines):
        declarations = body['declarations']
        if not isinstance(declarations, dict):
            raise ValueError
        use_ids = body.get('schema') == 'journal-close-2'
        keys = {account.id: str(account.id) if use_ids else account.reference for account in accounts}
        wallets = {keys[account.id]: account for account in accounts if account.account_type in ('cash', 'wallet')}
        relays = {keys[account.id]: account for account in accounts if account.account_type == 'treasury'}
        if set(declarations) - set(wallets):
            raise ValueError
        required = {ref for ref, account in wallets.items() if balances[account] or ref in declarations}
        results, issues = {}, bool(body['branch_issues'])
        expected_transfers, expected_variances = defaultdict(Decimal), {}
        posted_transfers, posted_variances = self._handover_pairs(lines, use_ids=use_ids)
        short_over = accounts.filtered(lambda account: account.active and account.account_type == 'short_over')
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
            targets = [str(_integer(t['wallet'])) if use_ids else t['wallet'] for t in transfers]
            invalid_transfers = (any(value <= 0 or target not in relays for target, value in zip(targets, values))
                                 or bool(values and (declared is None or sum(values) > declared)))
            if not invalid_transfers:
                for target, value in zip(targets, values):
                    expected_transfers[ref, target] += value
            if difference and len(short_over) == 1:
                expected_variances[ref] = (keys[short_over.id], difference)
            issues = (issues or declared is None or bool(difference and len(short_over) != 1) or invalid_transfers
                      or (account.is_cash and declared is not None and declared < 0))
            results[account.reference] = dict(account=account.name, expected=str(expected),
                                declared=str(declared) if declared is not None else None,
                                difference=str(difference) if difference is not None else None,
                                short=str(max(-difference, 0)) if difference is not None else None,
                                over=str(max(difference, 0)) if difference is not None else None,
                                declared_transfers=str(sum(values, Decimal(0))))
        return results, issues or expected_transfers != posted_transfers or expected_variances != posted_variances


class CashierLine(models.Model):
    _inherit = 'ab_sales_cashier_line'

    source_reference = fields.Char(string='Journal Line Reference', readonly=True, copy=False, groups='base.group_system')
    res_id = fields.Integer(string='Branch Record ID', readonly=True, copy=False)
    db_serial = fields.Integer(string='Branch Database Serial', related='header_id.db_serial', store=True, readonly=True)
    _branch_record_unique = models.UniqueIndex('(db_serial, res_id) WHERE res_id > 0')
    _mirror_line_unique = models.Constraint('UNIQUE(header_id, source_reference)', 'Duplicate journal line reference.')
