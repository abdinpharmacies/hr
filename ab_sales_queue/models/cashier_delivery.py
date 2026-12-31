from uuid import UUID, uuid5

import requests

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import LockError, UserError, ValidationError
from odoo.addons.ab_sales.models.record_sync import _record_retryable
from odoo.addons.ab_sales_cashier.models.journal import amount
from odoo.addons.queue_job.exception import FailedJobError, RetryableJobError


class CashierEntry(models.Model):
    _inherit = 'ab_sales_cashier_header'

    sales_queue_destination = fields.Char(string='Journal Delivery Destination', readonly=True, copy=False,
                                          groups='base.group_system')

    def _post_drawer_entry(self, drawer, user_id):
        destination = self.store_id.sudo().sales_stock_destination or self.env['ab_sales_inventory']._offline_destination()
        self.sudo().write({'sales_queue_destination': destination})
        super()._post_drawer_entry(drawer, user_id)
        self._queue_cashier_delivery()

    def _transport_metadata_fields(self):
        return super()._transport_metadata_fields() | {'sales_queue_destination'}

    def _queue_cashier_delivery(self):
        for entry in self.with_user(SUPERUSER_ID).with_context({}):
            if entry.state != 'posted' or not entry.entry_serial or entry.sync_state != 'queued':
                continue
            entry.with_delay(max_retries=0, identity_key=f'cashier-record/{entry.reference}')._run_cashier_delivery()

    def _cashier_entry_payload(self):
        self.ensure_one()
        document = self.return_id or self.sale_id
        current = self.entry_type in ('payment', 'refund')
        if current and (not document or not document.posted_at):
            raise ValidationError(_('The bill or refund has not reached Central yet.'))
        token = document.id if current else False
        payload = {
            'schema': 'journal-entry-2' if current else 'journal-entry-1', 'reference': self.reference, 'entry_type': self.entry_type,
            'res_id': self.id, 'json_metadata': self._sales_queue_header_metadata(),
            'entry_serial': self.entry_serial, 'shift_serial': self.shift_serial,
            'employee': self.employee_id.accid or False, 'operator': self.posted_by.login or False,
            'payment_date': fields.Datetime.to_string(self.payment_date),
            'posted_at': fields.Datetime.to_string(self.posted_at or self.payment_date),
            'settlement': token, 'previous': self.previous_handover_ref or False,
            'cutoff': self.cutoff_entry_serial, 'notes': self.notes or False,
            'lines': [
                dict(reference=str(uuid5(UUID(self.reference), f'line/{index}')),
                     res_id=line.id, account=line.account_id.id, sequence=line.sequence, kind=line.line_type,
                     amount=str(amount(line.amount)), pair=line.pair_reference or False, notes=line.notes or False,
                     json_metadata={})
                for index, line in enumerate(self.line_ids.sorted(lambda line: (line.sequence, line.id)), start=1)
            ],
        }
        if current:
            payload['db_serial'] = self.env['ab_sales_inventory']._offline_replica().db_serial
        return payload

    def _sales_queue_header_metadata(self):
        self.ensure_one()
        if self.return_id:
            return {'return_res_id': self.return_id.id}
        if self.sale_id:
            return {'sale_res_id': self.sale_id.id}
        return {}

    def _cashier_close_payload(self):
        self.ensure_one()
        close = self.close_report
        Account = self.env['ab_sales_cashier_account'].sudo().with_context(active_test=False)
        accounts = Account.search(Account._store_domain(self.store_id))
        ids_by_reference = {account.reference: account.id for account in accounts}
        declarations = {}
        try:
            for reference, row in close['declarations'].items():
                if 'transfers' in row:
                    row = dict(row, transfers=[dict(transfer, wallet=ids_by_reference[transfer['wallet']])
                                               for transfer in row['transfers']])
                declarations[str(ids_by_reference[reference])] = row
        except KeyError:
            raise ValidationError(_('Central could not accept the cashier entry yet.')) from None
        cutoff = self.cutoff_entry_serial
        prior = self.search(fields.Domain('store_id', '=', self.store_id.id) & fields.Domain('state', '=', 'posted')
                            & fields.Domain('entry_serial', '=', cutoff), limit=2) if cutoff else self.browse()
        return {
            'schema': 'journal-close-2', 'reference': self.reference, 'cutoff_reference': prior.reference if len(prior) == 1 else False,
            'entry_serial': self.entry_serial, 'shift_serial': self.shift_serial, 'cutoff': cutoff,
            'previous': self.previous_handover_ref, 'employee': self.employee_id.accid or False,
            'payment_date': fields.Datetime.to_string(self.payment_date), 'notes': self.notes or False,
            'declarations': declarations, 'branch_issues': close.get('issues', []),
        }

    def _run_cashier_delivery(self):
        self.ensure_one()
        rejection = None
        try:
            # Commit the delivery state independently of the queue job, which
            # rolls back its own transaction when a job fails.
            with self.env.registry.cursor() as delivery_cr:
                delivery_env = api.Environment(delivery_cr, self.env.uid, self.env.context)
                entry = self.with_env(delivery_env).exists()
                if not entry:
                    raise FailedJobError(_('The original cashier entry is no longer available.'))
                if job_uuid := delivery_env.context.get('job_uuid'):
                    job = delivery_env['queue.job'].sudo().search(fields.Domain('uuid', '=', job_uuid), limit=1)
                    if not job or job.identity_key != f'cashier-record/{entry.reference}':
                        # A reset may reuse a record ID, but never an already queued reference.
                        raise FailedJobError(_('The job does not match the original cashier entry.'))
                try:
                    state = entry._deliver_cashier_record(raise_rejection=True)
                except FailedJobError as exc:
                    rejection = exc
                else:
                    if state != 'retry' and entry.sync_state != 'received':
                        raise FailedJobError(_('Central has not acknowledged this delivery.'))
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc
        if rejection:
            raise rejection
        if state == 'retry':
            raise RetryableJobError(_('Central could not accept the cashier entry yet.'), seconds=60)

    def _deliver_cashier_record(self, *, manual=False, raise_rejection=False):
        self.ensure_one()
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        eligible = ('queued', 'attention') if manual else ('queued',)
        if self.state != 'posted' or self.sync_state not in eligible:
            return 'done'
        store = self.store_id
        try:
            inventory = self.env['ab_sales_inventory']
            replica = inventory._offline_replica()
            if not inventory._offline_enabled() or not replica.active or store not in replica.allowed_sales_store_ids:
                raise ValidationError(_('Cashier delivery is pinned to another Central destination.'))
            destination = inventory._offline_destination()
            known = {value for value in (self.sales_queue_destination, store.sudo().sales_stock_destination) if value}
            if not known or known - {destination}:
                raise ValidationError(_('Cashier delivery is pinned to another Central destination.'))
            if self.entry_type == 'handover' and not self.close_report:
                raise ValidationError(_('The handover has no closing report to send to Central.'))
            api = self.env['ab_sales_cashier_api']
            journal = api._send_central_wallet_request(store, 'journal', self._cashier_entry_payload())
            self._check_cashier_sync_result(journal, ('received', 'waiting_document'))
            if journal['state'] == 'waiting_document':
                self._write_transport_metadata({'sync_state': 'queued'})
                return 'retry'
            if self.entry_type == 'handover':
                result = api._send_central_wallet_request(store, 'confirm', self._cashier_close_payload())
                self._check_cashier_sync_result(result, ('received', 'needs_review', 'waiting_journal'))
                # The close may already be durably stored but still awaiting
                # earlier journal entries. Re-check with its original reference.
                if result['state'] == 'waiting_journal':
                    self._write_transport_metadata({'sync_state': 'queued'})
                    return 'retry'
                self._record_delivery(result['state'])
        except (requests.RequestException, UserError) as exc:
            if _record_retryable(exc):
                self._write_transport_metadata({'sync_state': 'queued'})
                return 'retry'
            self._write_transport_metadata({'sync_state': 'attention'})
            if raise_rejection:
                if isinstance(exc, requests.HTTPError) and exc.response is not None:
                    reason = _('Central refused the cashier entry (HTTP %s).', exc.response.status_code)
                    try:
                        body = exc.response.json()
                    except ValueError:
                        body = {}
                    if isinstance(body, dict):
                        detail = body.get('message') or body.get('error')
                        if isinstance(detail, str) and detail.strip():
                            reason = f'{reason} {detail.strip()[:400]}'
                else:
                    reason = str(exc)
                raise FailedJobError(reason) from None
            return 'attention'
        self._write_transport_metadata({'sync_state': 'received'})
        return 'done'

    def _check_cashier_sync_result(self, result, states):
        if result.get('reference') != self.reference or result.get('shift_serial') != self.shift_serial:
            raise ValidationError(_('Central returned an unrelated cashier acknowledgement.'))
        if result.get('state') not in states:
            raise ValidationError(_('Central returned an invalid cashier acknowledgement.'))


class Store(models.Model):
    _inherit = 'ab_store'

    def _queue_cashier_recovery(self, after=0):
        for store in self.with_user(SUPERUSER_ID).with_context({}):
            store.with_delay(max_retries=0, identity_key=f'cashier-backfill/{store.id}/{after}') \
                ._recover_cashier_entries(after)

    def _recover_cashier_entries(self, after):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or self not in replica.allowed_sales_store_ids:
            return
        entries = self.env['ab_sales_cashier_header'].search(
            fields.Domain('id', '>', after) & fields.Domain('store_id', '=', self.id)
            & fields.Domain('state', '=', 'posted') & fields.Domain('sync_state', '=', 'queued'), order='id', limit=100,
        )
        entries._queue_cashier_delivery()
        if len(entries) == 100:
            self._queue_cashier_recovery(entries[-1].id)


class CashierAPI(models.TransientModel):
    _inherit = 'ab_sales_cashier_api'

    def _schedule_cashier_close_delivery(self, store):
        super()._schedule_cashier_close_delivery(store)
        self._pending_closes(store, limit=20)._queue_cashier_delivery()
        return True
