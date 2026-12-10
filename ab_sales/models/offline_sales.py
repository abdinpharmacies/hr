"""Durable stock delivery, including ordered Branch-owned events."""

import requests
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


def central_unreachable(error):
    if isinstance(error, requests.exceptions.SSLError):
        return False
    if isinstance(error, requests.HTTPError):
        return error.response is not None and error.response.status_code in (502, 503, 504)
    return isinstance(error, (requests.Timeout, requests.ConnectionError))


SYNC_STATES = [('queued', 'Queued'), ('received', 'Synced'), ('attention', 'Needs attention')]


class SalesOutbox(models.AbstractModel):
    _name = 'ab_sales_outbox_mixin'
    _description = 'Branch document delivery'

    sync_state = fields.Selection(SYNC_STATES, readonly=True, copy=False, index=True)
    sync_next_retry_at = fields.Datetime(readonly=True, copy=False, index=True)
    # Retained legacy columns for historical inspection only.
    sales_offline_waiting = fields.Boolean(readonly=True)
    sales_outbox_sequence = fields.Integer(readonly=True, index=True)

    def _offline_write(self, vals):
        assert set(vals) <= {'sync_state', 'sync_next_retry_at'}
        self.sudo().write(vals)

    def _deliver_sales_stock_now(self, retry=False):
        """Keep the POS retry entry point without sending stock from checkout."""
        self.ensure_one()
        self.check_access('read')
        if self.sync_state == 'queued' and self.posted_at:
            self.env['ab_sales_inventory']._sales_stock_scope(self.store_id)
            self._schedule_record_delivery()


class SalesHeader(models.Model):
    _name = 'ab_sales_header'
    _inherit = ['ab_sales_header', 'ab_sales_outbox_mixin']

    @api.model
    def _cron_offline_sales(self):
        self._deliver_due_record_sync()
        inventory = self.env['ab_sales_inventory']
        if inventory._offline_enabled() and inventory._sales_stock_client():
            self.env['ab_inventory_header']._send_sales_purchase_receipts(inventory._offline_destination())

    @api.model
    def action_sync_offline_sales(self):
        if not self.env.is_system():
            raise AccessError(_('Only system administrators can manage connections.'))
        self._schedule_sales_recovery()
        return True

    @api.model
    def _schedule_sales_recovery(self):
        self._deliver_due_record_sync(manual=True)


class ReturnHeader(models.Model):
    _name = 'ab_sales_return_header'
    _inherit = ['ab_sales_return_header', 'ab_sales_outbox_mixin']


class SalesLine(models.Model):
    _inherit = 'ab_sales_line'

    stock_evidence_json = fields.Json(readonly=True, copy=False, groups='base.group_system')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env['ab_sales_header']._submission_internal() and any(
                vals.get('stock_evidence_json') for vals in vals_list):
            raise AccessError(_('Posted sales stock movements cannot be changed.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'stock_evidence_json' in vals and not self.env['ab_sales_header']._submission_internal():
            raise AccessError(_('Posted sales stock movements cannot be changed.'))
        return super().write(vals)
