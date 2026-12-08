from uuid import UUID, uuid5

import requests

from odoo import SUPERUSER_ID, _, fields, models
from odoo.exceptions import LockError, ValidationError
from odoo.addons.ab_sales_cashier.models.journal import amount
from odoo.addons.queue_job.exception import RetryableJobError


class CashierCursor(models.Model):
    _inherit = 'ab_cashier_handover_cursor'

    def _post(self, entry, user_id):
        # This pins the local configuration, not a network request.
        destination = self.store_id.sudo().sales_stock_destination or self._delivery_destination()
        entry.sudo().write({'sales_queue_destination': destination})
        result = super()._post(entry, user_id)
        if entry.entry_type in ('opening', 'handover'):
            entry._queue_cashier_delivery()
        return result


class CashierEntry(models.Model):
    _inherit = 'ab_sales_cashier_header'

    sales_queue_destination = fields.Char(string='Journal Delivery Destination', readonly=True, copy=False,
                                          groups='base.group_system')
    sales_queue_entry_sent = fields.Boolean(string='Journal Delivered', readonly=True, copy=False,
                                             groups='base.group_system')
    sales_queue_close_sent = fields.Boolean(string='Close Delivered', readonly=True, copy=False,
                                             groups='base.group_system')

    sales_queue_payload = fields.Json(string='Journal Delivery Payload', readonly=True, copy=False,
                                      groups='base.group_system')

    def _settle(self, sale, return_header=False):
        entry_id, created = super()._settle(sale, return_header)
        if created:
            self.browse(entry_id)._queue_cashier_delivery()
        return entry_id, created

    def _transport_metadata_fields(self):
        return super()._transport_metadata_fields() | {
            'sales_queue_destination', 'sales_queue_entry_sent', 'sales_queue_close_sent', 'sales_queue_payload',
        }

    def _queue_cashier_delivery(self):
        for entry in self.with_user(SUPERUSER_ID).with_context({}):
            if entry.state != 'posted' or not entry.entry_serial:
                continue
            close_needed = entry.entry_type == 'handover' and entry.close_report and not entry.sales_queue_close_sent
            if not entry.sales_queue_payload and (close_needed or not entry.sales_queue_entry_sent):
                snapshots = {'journal': entry._cashier_entry_payload()}
                if entry.entry_type == 'handover' and entry.close_report:
                    snapshots['close'] = entry._cashier_close_payload()
                entry._write_transport_metadata({'sales_queue_payload': snapshots})
            if close_needed:
                entry.with_delay(priority=5, max_retries=0, identity_key=f'cashier-close/{entry.reference}') \
                    ._send_queued_cashier('close')
            if not entry.sales_queue_entry_sent:
                entry.with_delay(max_retries=0, identity_key=f'cashier-entry/{entry.reference}') \
                    ._send_queued_cashier('journal')

    def _cashier_entry_payload(self):
        self.ensure_one()
        document = self.return_id or self.sale_id
        event = 'refund' if self.entry_type == 'refund' else 'payment'
        envelopes = (document.sudo().sync_json or {}).get('events', []) if document else []
        token = next((e['payload']['token'] for e in envelopes if e['payload']['kind'] == event), False)
        return {
            'schema': 'journal-entry-1', 'reference': self.reference, 'entry_type': self.entry_type,
            'res_id': self.id, 'json_metadata': self._sales_queue_header_metadata(),
            'entry_serial': self.entry_serial, 'shift_serial': self.shift_serial,
            'employee': self.employee_id.accid or False, 'operator': self.posted_by.login or False,
            'payment_date': fields.Datetime.to_string(self.payment_date),
            'posted_at': fields.Datetime.to_string(self.posted_at or self.payment_date),
            'settlement': token, 'previous': self.previous_handover_ref or False,
            'cutoff': self.cutoff_entry_serial, 'notes': self.notes or False,
            'lines': [
                dict(reference=str(uuid5(UUID(self.reference), f'line/{index}')),
                     res_id=line.id, account=line.account_id.reference, sequence=line.sequence, kind=line.line_type,
                     amount=str(amount(line.amount)), pair=line.pair_reference or False, notes=line.notes or False,
                     json_metadata=line._sales_queue_line_metadata())
                for index, line in enumerate(self.line_ids.sorted(lambda line: (line.sequence, line.id)), start=1)
                if line.line_type != 'handover_total'
            ],
        }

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
        cutoff = self.cutoff_entry_serial
        prior = self.search(fields.Domain('store_id', '=', self.store_id.id) & fields.Domain('state', '=', 'posted')
                            & fields.Domain('entry_serial', '=', cutoff), limit=2) if cutoff else self.browse()
        return {
            'schema': 'journal-close-1', 'reference': self.reference, 'cutoff_reference': prior.reference if len(prior) == 1 else False,
            'entry_serial': self.entry_serial, 'shift_serial': self.shift_serial, 'cutoff': cutoff,
            'previous': self.previous_handover_ref, 'employee': self.employee_id.accid or False,
            'payment_date': fields.Datetime.to_string(self.payment_date), 'notes': self.notes or False,
            'declarations': close['declarations'], 'branch_issues': close.get('issues', []),
        }

    def _send_queued_cashier(self, kind):
        self.ensure_one()
        is_close = kind == 'close'
        flag = 'sales_queue_close_sent' if is_close else 'sales_queue_entry_sent'
        if self.state != 'posted' or self[flag]:
            return
        store = self.store_id
        inventory = self.env['ab_sales_inventory']
        cursor = self.env['ab_cashier_handover_cursor']._for_store(store)
        destination = cursor._delivery_destination() if cursor else inventory._offline_destination()
        document = self.return_id or self.sale_id
        saved_destination = (document.sudo().sync_json or {}).get('destination') if document else False
        known = {value for value in (self.sales_queue_destination, saved_destination, store.sales_stock_destination) if value}
        if known - {destination}:
            raise ValidationError(_('Cashier delivery is pinned to another Central destination.'))
        payload = self.sales_queue_payload[kind]
        try:
            result = self.env['ab_sales_cashier_api']._send_central_wallet_request(store, 'confirm' if is_close else 'journal', payload)
        except requests.HTTPError as exc:
            if exc.response.status_code in (408, 409, 425, 429) or exc.response.status_code >= 500:
                raise RetryableJobError(_('Central could not accept the cashier entry yet.'), seconds=60) from None
            raise ValidationError(_('Central refused the cashier entry (HTTP %s).', exc.response.status_code)) from None
        except requests.exceptions.SSLError:
            raise ValidationError(_('Central cashier TLS verification failed.')) from None
        except (requests.Timeout, requests.ConnectionError):
            raise RetryableJobError(_('Central cashier connection is unavailable.'), seconds=60) from None
        state = result.get('state')
        if result.get('reference') != self.reference or result.get('shift_serial') != self.shift_serial:
            raise ValidationError(_('Central returned an unrelated cashier acknowledgement.'))
        if not is_close and state == 'waiting_document':
            raise RetryableJobError(_('The bill or refund has not reached Central yet.'), seconds=60)
        if state not in (('received', 'needs_review', 'waiting_journal') if is_close else ('received',)):
            raise ValidationError(_('Central returned an invalid cashier acknowledgement.'))
        try:
            self.lock_for_update(allow_referencing=True)
            self.invalidate_recordset()
            self._write_transport_metadata({flag: True, 'sales_queue_destination': destination})
            if is_close:
                self._record_delivery('needs_review' if state == 'needs_review' else 'received')
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc


class CashierLine(models.Model):
    _inherit = 'ab_sales_cashier_line'

    def _sales_queue_line_metadata(self):
        self.ensure_one()
        return {'account_reference': self.account_id.reference}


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
            & fields.Domain('state', '=', 'posted') & fields.Domain('entry_serial', '>', 0), order='id', limit=100,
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
