import logging
from contextlib import contextmanager

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import LockError, UserError
from odoo.addons.queue_job.exception import FailedJobError, RetryableJobError


_logger = logging.getLogger(__name__)

_DOCUMENT_DELIVERY_JOBS = {
    ('ab_inventory_header', '_retry_sales_purchase_receipt'),
    ('ab_store', '_run_record_inventory_job'),
    ('ab_sales_header', '_run_record_document_job'),
    ('ab_sales_return_header', '_run_record_document_job'),
    ('ab_sales_cashier_header', '_run_cashier_delivery'),
}


class QueueJob(models.Model):
    _inherit = 'queue.job'

    def button_done(self):
        if any((job.model_name, job.method_name) in _DOCUMENT_DELIVERY_JOBS for job in self):
            raise UserError(_('Retry the delivery to get Central’s acknowledgement before marking it done.'))
        return super().button_done()


class _DeliveryRejected(Exception):
    pass


def _keep_delivery_queued(records, deliver):
    try:
        with records.env.cr.savepoint():
            state = deliver()
            if state == 'attention':
                # Do not commit a new Attention state, even in the hourly fallback.
                raise _DeliveryRejected
            return state
    except _DeliveryRejected:
        return 'retry'


@contextmanager
def _retry_delivery_job(records):
    try:
        with records.env.cr.savepoint():
            yield
    except (FailedJobError, RetryableJobError):
        raise
    except LockError as exc:
        raise RetryableJobError(str(exc), seconds=10) from exc
    except Exception as exc:
        _logger.exception('Branch %s %s delivery failed; retrying', records._name, records.ids)
        raise RetryableJobError(records.env._('The bill or refund has not reached Central yet.'), seconds=60) from exc


class InventoryHeader(models.Model):
    _inherit = 'ab_inventory_header'

    def _schedule_sales_purchase_delivery(self):
        for receipt in self.with_user(SUPERUSER_ID).with_context({}):
            receipt.with_delay(eta=60, max_retries=0, identity_key=f'purchase-receipt/{receipt.sales_operation_id}') \
                ._retry_sales_purchase_receipt()

    def _retry_sales_purchase_receipt(self):
        self.ensure_one()
        try:
            # Keep any rejection and receipt metadata when the queue job fails.
            with self.env.registry.cursor() as delivery_cr:
                delivery_env = api.Environment(delivery_cr, self.env.uid, self.env.context)
                receipt = self.with_env(delivery_env)
                receipt._deliver_sales_purchase_receipt(delivery_env['ab_sales_inventory']._offline_destination())
                state = receipt.sales_purchase_state
                reason = (receipt.sales_purchase_payload or {}).get('central_state')
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc
        if state == 'queued':
            raise RetryableJobError(_('Central has not confirmed the purchase receipt.'), seconds=60)
        if state != 'received':
            message = _('Central has not acknowledged this delivery.')
            raise FailedJobError(f'{message} {reason}' if reason else message)


class Store(models.Model):
    _inherit = 'ab_store'

    def _schedule_record_inventory_delivery(self):
        for store in self.with_user(SUPERUSER_ID).with_context({}):
            store.with_delay(max_retries=0, identity_key=store._record_inventory_job_key())._run_record_inventory_job()

    def _record_inventory_job_key(self):
        self.ensure_one()
        return f'branch-record-inventory/{self.id}'

    def _deliver_record_inventory(self, limit=100, *, manual=False):
        deliver = super()._deliver_record_inventory
        return _keep_delivery_queued(self, lambda: deliver(limit=limit, manual=manual))

    def _run_record_inventory_job(self):
        with _retry_delivery_job(self):
            state = self._deliver_record_inventory()
            if state == 'retry':
                raise RetryableJobError(_('The bill or refund has not reached Central yet.'), seconds=60)
            if state == 'more':
                self._schedule_record_inventory_delivery()

    def _deliver_queued_sales_stock(self):
        # Queued jobs created before the replacement must not replay old events.
        return


class RecordDelivery(models.AbstractModel):
    _inherit = 'ab_sales_outbox_mixin'

    def _schedule_record_delivery(self):
        for document in self.with_user(SUPERUSER_ID).with_context({}):
            document.with_delay(priority=5, max_retries=0,
                               identity_key=f'branch-record/{document._name}/{document.id}')._run_record_document_job()

    def _deliver_record_document(self):
        return _keep_delivery_queued(self, super()._deliver_record_document)

    def _run_record_document_job(self):
        with _retry_delivery_job(self):
            state = self._deliver_record_document()
            if state == 'retry':
                raise RetryableJobError(_('The bill or refund has not reached Central yet.'), seconds=60)
            if self.sync_state != 'received':
                raise FailedJobError(_('Central has not acknowledged this delivery.'))


class SalesHeader(models.Model):
    _inherit = 'ab_sales_header'

    @api.model
    def _schedule_sales_recovery(self):
        super()._schedule_sales_recovery()
        self._deliver_record_cashier(manual=True)

    @api.model
    def _cron_offline_sales(self):
        super()._cron_offline_sales()
        self._deliver_record_cashier()

    @api.model
    def _deliver_record_cashier(self, *, manual=False):
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active:
            return
        entries = self.env['ab_sales_cashier_header'].sudo().search([
            ('store_id', 'in', replica.allowed_sales_store_ids.ids), ('state', '=', 'posted'),
            ('sync_state', 'in', ['queued', 'attention'] if manual else ['queued']),
        ], order='id', limit=50)
        for entry in entries:
            try:
                entry._deliver_cashier_record(manual=manual)
            except LockError:
                continue
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return
