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

    def _schedule_record_inventory_delivery(self):
        for store in self.with_user(SUPERUSER_ID).with_context({}):
            store.with_delay(max_retries=0, identity_key=store._record_inventory_job_key())._run_record_inventory_job()

    def _record_inventory_job_key(self):
        self.ensure_one()
        return f'branch-record-inventory/{self.id}'

    def _run_record_inventory_job(self):
        try:
            state = self._deliver_record_inventory()
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc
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

    def _run_record_document_job(self):
        try:
            state = self._deliver_record_document()
        except LockError as exc:
            raise RetryableJobError(str(exc), seconds=10) from exc
        if state == 'retry':
            raise RetryableJobError(_('The bill or refund has not reached Central yet.'), seconds=60)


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
