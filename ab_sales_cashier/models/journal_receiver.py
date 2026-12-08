from hashlib import sha256
import json
from uuid import UUID

from odoo import fields, models
from odoo.exceptions import AccessError, LockError, UserError

from .journal import amount


class JournalReceiver(models.Model):
    _inherit = 'ab_sales_cashier_header'

    _store_shift_unique = models.UniqueIndex("(store_id, shift_serial) WHERE entry_type = 'handover'")

    def _receive_summary(self, binding, store, data, previous_origin=False):
        if not binding.replica_id.receive_branch_sales:
            raise AccessError('forbidden')
        required = {
            'origin',
            'store',
            'schema',
            'reference',
            'previous',
            'employee',
            'entry_serial',
            'shift_serial',
            'cutoff',
            'payment_date',
            'totals',
        }
        if set(data) != required or data['schema'] != 'journal-1':
            raise ValueError
        ref = str(UUID(data['reference']))
        serial, shift, cutoff = (data[k] for k in ('entry_serial', 'shift_serial', 'cutoff'))
        if (
            any(type(n) is not int or n < 1 for n in (serial, shift))
            or type(cutoff) is not int
            or not 0 <= cutoff < serial
        ):
            raise ValueError
        totals = data['totals']
        if not isinstance(totals, dict) or len(totals) > 10000:
            raise ValueError
        if any(str(UUID(k)) != k for k in totals):
            raise ValueError
        totals = {k: amount(v) for k, v in totals.items()}
        date = fields.Datetime.to_datetime(data['payment_date'])
        store.lock_for_update(allow_referencing=True)
        existing = self.search([('reference', '=', ref)], limit=1)
        if existing:
            if (
                existing.origin_uuid != binding.origin
                or existing.store_id != store
                or existing.shift_serial != shift
                or existing.entry_serial != serial
                or existing.previous_handover_ref != data['previous']
                or existing.cutoff_entry_serial != cutoff
                or existing.payment_date != date
                or existing.employee_id.accid != data['employee']
                or {l.account_id.reference: amount(l.amount) for l in existing.line_ids} != totals
            ):
                raise AccessError('conflicting summary')
        else:
            last = self.search(
                [('store_id', '=', store.id), ('entry_type', '=', 'handover'), ('state', '=', 'posted')],
                order='shift_serial desc',
                limit=1,
            )
            if (
                shift != (last.shift_serial or 0) + 1
                or data['previous'] != (last.reference or 'initial')
                or (last and (last.origin_uuid not in (binding.origin, previous_origin) or cutoff < last.entry_serial))
            ):
                raise ValueError
            employees = self.env['ab_hr_employee'].search([('accid', '=', data['employee'])], limit=2)
            if not data['employee'] or len(employees) != 1:
                raise ValueError
            Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
            accounts = Account.search(
                Account._store_domain(store) & fields.Domain('reference', 'in', list(totals))
            )
            if len(accounts) != len(totals):
                raise AccessError('account outside store')
            existing = self.create(
                dict(
                    reference=ref,
                    origin_uuid=binding.origin,
                    db_serial=binding.replica_id.db_serial,
                    store_id=store.id,
                    shift_serial=shift,
                    entry_serial=serial,
                    cutoff_entry_serial=cutoff,
                    previous_handover_ref=data['previous'],
                    employee_id=employees.id,
                    posted_by=binding.user_id.id,
                    payment_date=date,
                    entry_type='handover',
                    line_ids=[
                        fields.Command.create(
                            dict(account_id=a.id, line_type='handover_total', amount=totals[a.reference])
                        )
                        for a in accounts
                    ],
                )
            )
            existing.write(dict(state='posted', posted_at=fields.Datetime.now()))
        return {'state': 'closed', 'reference': ref, 'shift_serial': shift}


class CashierCloseReport(models.Model):
    _name = 'ab_cashier_close_report'
    _description = 'Cashier Close Report'
    _rec_name = 'reference'
    _order = 'id desc'

    reference = fields.Char(required=True, readonly=True, index=True)
    replica_id = fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict')
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    company_id = fields.Many2one(related='store_id.sales_company_id', store=True, index=True)
    fingerprint = fields.Char(required=True, readonly=True)
    payload = fields.Text(string='Original Report', required=True, readonly=True)
    state = fields.Selection(
        [('received', 'Received'), ('waiting_journal', 'Waiting for Journal'), ('needs_review', 'Needs Review')],
        required=True, readonly=True, index=True,
    )
    review_reason = fields.Selection(
        [
            ('declared', 'Branch Reported Discrepancies'),
            ('conflict', 'Conflicting Close Reference'),
            ('journal', 'Journal or Account Mismatch'),
        ],
        readonly=True,
    )
    _report_unique = models.Constraint(
        'UNIQUE(replica_id, store_id, reference, fingerprint)', 'This close report already exists.',
    )

    def _receive_report(self, binding, store, body):
        # Transport scope has already been authenticated by the controller.
        # Require only an envelope with a stable retry key; don't reject a
        # financial discrepancy or an unknown account/employee.
        reference = body.get('reference')
        if not isinstance(reference, str) or str(UUID(reference)) != reference:
            raise ValueError
        data = {k: v for k, v in body.items() if k not in ('origin', 'store')}
        payload = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
        fingerprint = sha256(payload.encode()).hexdigest()
        store.lock_for_update(allow_referencing=True)
        scope = [
            ('store_id', '=', store.id), ('replica_id', '=', binding.replica_id.id), ('reference', '=', reference),
        ]
        existing = self.search([*scope, ('fingerprint', '=', fingerprint)], limit=1)
        if not existing:
            reason = False
            if self.search_count(scope, limit=1):
                reason = 'conflict'
            elif data.get('issues'):
                reason = 'declared'
            else:
                try:
                    with self.env.cr.savepoint():
                        self._post_verified_report(binding, store, body)
                except LockError:
                    raise
                except (UserError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
                    reason = 'journal'
            existing = self.create(dict(
                reference=reference, replica_id=binding.replica_id.id, store_id=store.id, fingerprint=fingerprint,
                payload=payload, state='needs_review' if reason else 'received', review_reason=reason,
            ))
        return dict(state=existing.state, reference=reference, shift_serial=data.get('shift_serial'))

    def _post_verified_report(self, binding, store, body):
        declared = body['declarations']
        counts = body['counts']
        if not isinstance(declared, dict) or not isinstance(counts, list):
            raise ValueError
        wallets = [row['wallet'] for row in counts]
        if len(wallets) != len(declared) or set(wallets) != set(declared):
            raise ValueError
        refs = set(wallets) | set(body['totals'])
        for row in counts:
            original = declared[row['wallet']]
            if amount(row['expected']) != amount(row['declared']) or amount(row['declared']) != amount(original['amount']):
                raise ValueError
            transfers = original.get('transfers', [])
            if not isinstance(transfers, list):
                raise ValueError
            refs.update(t['wallet'] for t in transfers)
            values = [amount(t['amount']) for t in transfers]
            if any(v <= 0 for v in values) or (values and sum(values) > amount(row['declared'])):
                raise ValueError
        Account = self.env['ab_sales_cashier_account'].with_context(active_test=False)
        accounts = Account.search(Account._store_domain(store) & fields.Domain('reference', 'in', list(refs)))
        if len(accounts) != len(refs):
            raise ValueError
        if not all(type(body[k]) is int and 0 <= body[k] < 2**31 for k in ('cutoff', 'entry_serial', 'shift_serial')):
            raise ValueError
        if body['entry_serial'] != body['cutoff'] + 1:
            raise ValueError
        previous_origin = body.get('previous_uuid')
        if previous_origin and (not isinstance(previous_origin, str) or str(UUID(previous_origin)) != previous_origin):
            raise ValueError
        keys = (
            'origin', 'store', 'reference', 'previous', 'employee', 'entry_serial', 'shift_serial',
            'cutoff', 'payment_date', 'totals',
        )
        self.env['ab_sales_cashier_header']._receive_summary(
            binding, store, dict({key: body[key] for key in keys}, schema='journal-1'),
            previous_origin=previous_origin if '-hdd:' in binding.origin else False,
        )
