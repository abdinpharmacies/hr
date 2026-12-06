from uuid import UUID

from odoo import models, fields
from odoo.exceptions import AccessError

from .journal import amount


class JournalReceiver(models.Model):
    _inherit = 'ab_sales_cashier_header'

    _store_shift_unique = models.UniqueIndex("(store_id, shift_serial) WHERE entry_type = 'handover'")

    def _receive_summary(self, binding, store, data):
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
                or (last and (last.origin_uuid != binding.origin or cutoff < last.entry_serial))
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
