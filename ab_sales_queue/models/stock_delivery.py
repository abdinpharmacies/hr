from math import ceil

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import LockError
from odoo.addons.queue_job.exception import RetryableJobError


class InventoryHeader(models.Model):
    _inherit = 'ab_inventory_header'

    def _schedule_sales_purchase_delivery(self):
        for receipt in self.with_user(SUPERUSER_ID).with_context({}):
            receipt.with_delay(eta=60, max_retries=0, identity_key=f'purchase-receipt/{receipt.sales_operation_id}') \
                ._retry_sales_purchase_receipt()

    def _retry_sales_purchase_receipt(self):
        self.ensure_one()
        if self.sales_purchase_state != 'queued':
            return
        try:
            self._deliver_sales_purchase_receipt(self.env['ab_sales_inventory']._offline_destination())
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc
        if self.sales_purchase_state == 'queued':
            raise RetryableJobError(_('Central has not confirmed the purchase receipt.'), seconds=60)


class Store(models.Model):
    _inherit = 'ab_store'

    def _uses_sales_stock_worker(self):
        return True

    def _schedule_sales_stock_delivery(self):
        self._queue_sales_stock_delivery()

    def _queue_sales_stock_delivery(self, eta=0):
        for store in self.with_user(SUPERUSER_ID).with_context({}):
            store.with_delay(eta=eta, max_retries=0, identity_key=f'sales-stock/{store.id}')._deliver_queued_sales_stock()

    def _deliver_queued_sales_stock(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or self not in replica.allowed_sales_store_ids:
            return
        if not inventory._sales_stock_client():
            raise RetryableJobError(_('The Central connection is not configured.'), seconds=300)
        destination = inventory._offline_destination()
        Sales = self.env['ab_sales_header']
        try:
            Sales._drain_local_stock_outbox(self, destination, limit=10)
            head = Sales._local_stock_outbox_head(self)
            delay = False
            if head and head.sync_state == 'queued':
                delay = self._sales_stock_retry_delay(head.sync_next_retry_at)
            # Keep the existing legacy path for events without a stock sequence.
            domain = fields.Domain('store_id', '=', self.id) & fields.Domain('sync_state', '=', 'queued')
            domain &= fields.Domain('sales_outbox_sequence', '=', 0)
            for model, flag in (('ab_sales_header', 'sales_stock_sale'), ('ab_sales_return_header', 'sales_stock_return')):
                docs = self.env[model].search(domain & fields.Domain(flag, '=', True), order='id', limit=11)
                if len(docs) > 10:
                    delay = min(delay or 30, 30)
                for doc in docs[:10]:
                    if model == 'ab_sales_return_header' and doc._origin_sale().sync_state != 'received':
                        delay = min(delay or 60, 60)
                        continue
                    if not doc.sync_next_retry_at or doc.sync_next_retry_at <= fields.Datetime.now():
                        doc._offline_send(destination)
                    if doc.sync_state == 'queued':
                        next_delay = self._sales_stock_retry_delay(doc.sync_next_retry_at)
                        delay = min(delay or next_delay, next_delay)
            if delay:
                # Commit acknowledgements and enqueue the next pass together.
                self._queue_sales_stock_delivery(eta=delay)
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc

    @api.model
    def _sales_stock_retry_delay(self, when):
        return max(1, ceil((when - fields.Datetime.now()).total_seconds())) if when else 1


class SalesHeader(models.Model):
    _inherit = 'ab_sales_header'

    def _write_submission_state(self, vals):
        snapshot = vals.get('sync_json') or {}
        events = snapshot.get('events') or []
        if vals.get('status') == 'pending' and snapshot.get('sales_stock') and len(events) == 1:
            self.ensure_one()
            event = events[0]['payload']
            if event['kind'] == 'sale' and self.status in ('prepending', 'rejected'):
                # Freeze extensions alongside the initial event, never on retry.
                lines = {line.id: line for line in self.line_ids}
                rows = []
                for row in event['lines']:
                    line = lines[row['line']]
                    rows.append(dict(row, json_metadata=line._sales_queue_line_metadata()))
                event = dict(event, lines=rows, json_metadata=self._sales_queue_header_metadata())
                vals = dict(vals, sync_json=dict(snapshot, events=[dict(events[0], payload=event)]))
        return super()._write_submission_state(vals)

    def _sales_queue_header_metadata(self):
        self.ensure_one()
        return {'is_delivery': self.is_delivery}

    @api.model
    def _schedule_sales_recovery(self):
        inventory = self.env['ab_sales_inventory']
        if not inventory._offline_enabled():
            return
        replica = inventory._offline_replica()
        stores = replica.allowed_sales_store_ids if replica.active else self.env['ab_store']
        stores._schedule_sales_stock_delivery()
        Inventory = self.env['ab_inventory_header'].sudo()
        Inventory.search(fields.Domain('store_id', 'in', stores.ids)
                         & fields.Domain('sales_purchase_state', '=', 'queued'))._schedule_sales_purchase_delivery()
        stores._queue_cashier_recovery()



class SalesLine(models.Model):
    _inherit = 'ab_sales_line'

    def _sales_queue_line_metadata(self):
        self.ensure_one()
        return {'net_amount': self.net_amount}
