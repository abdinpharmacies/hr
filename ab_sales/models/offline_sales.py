"""Durable stock delivery, including ordered Branch-owned events."""
from datetime import timedelta
from uuid import UUID, uuid5

import requests
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


def central_unreachable(error):
    if isinstance(error, requests.exceptions.SSLError):
        return False
    if isinstance(error, requests.HTTPError):
        return error.response is not None and error.response.status_code in (502, 503, 504)
    return isinstance(error, (requests.Timeout, requests.ConnectionError))


class SalesOutbox(models.AbstractModel):
    _name = 'ab_sales_outbox_mixin'
    _description = 'Branch document delivery'

    sync_state = fields.Selection([('draft', 'Local draft'), ('queued', 'Queued'),
        ('received', 'Received'), ('attention', 'Needs attention')], readonly=True, copy=False, index=True)
    sync_next_retry_at = fields.Datetime(readonly=True, copy=False, index=True)
    sync_json = fields.Json(readonly=True, copy=False, groups='base.group_system')
    sales_offline_waiting = fields.Boolean(compute='_compute_sales_offline_waiting', store=True)
    sales_outbox_sequence = fields.Integer(compute='_compute_sales_outbox_sequence', store=True, index=True)

    @api.depends('sync_json')
    def _compute_sales_outbox_sequence(self):
        for document in self:
            events = (document.sudo().sync_json or {}).get('events', [])
            head = next((event for event in events if not event.get('reference')), {})
            document.sales_outbox_sequence = head.get('payload', {}).get('stock_sequence', 0)

    @api.depends('sync_state', 'sync_json')
    def _compute_sales_offline_waiting(self):
        for document in self:
            data = document.sudo().sync_json or {}
            document.sales_offline_waiting = bool(
                document.sync_state == 'queued' and data.get('sales_stock') and data.get('central_unreachable') is True
            )

    def _offline_write(self, vals):
        """Delegate to the native engine's guarded write for outbox columns only."""
        assert set(vals) <= {'sync_state', 'sync_json', 'sync_next_retry_at'}
        self.sudo().write(vals)

    def _offline_send(self, destination, sequence=0):
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        data = dict(self.sudo().sync_json or {})
        events = data.get('events', [])
        if (not data.get('sales_stock') or not events or self.sync_state != 'queued'
                or self.sales_outbox_sequence != sequence):
            return
        if data.get('destination') != destination:
            self._offline_write({'sync_state': 'attention'})
            return
        return self._send_sales_stock(data, events, single=bool(sequence))

    def _deliver_sales_stock_now(self, retry=False):
        """At the RPC boundary, commit the local movement before calling Central."""
        self.ensure_one()
        self.check_access('read')
        if self.sync_state != 'queued' or not (self.sudo().sync_json or {}).get('sales_stock'):
            return
        stock = self.env['ab_sales_inventory']
        # The POS and cashier workflows already authorize the transition.
        # Posted documents stay read-only; _offline_write only saves delivery metadata.
        stock._sales_stock_scope(self.store_id)
        if self.store_id._uses_sales_stock_worker():
            self.store_id._schedule_sales_stock_delivery()
            return
        if self.sales_outbox_sequence:
            if retry:
                self.store_id._schedule_sales_stock_delivery()
            return
        if self.sales_offline_waiting and not retry:
            return
        destination = stock._offline_destination()
        # Keep the event token and local movement durable if Central commits but
        # its response is lost. Never call this helper from inside a savepoint.
        self.env.cr.commit()
        self._offline_send(destination)

    def _send_sales_stock(self, data, events, *, single=False):
        stock = self.env['ab_sales_inventory']
        for envelope in events:
            if envelope.get('reference'):
                continue
            event = envelope['payload']
            action = {'sale': 'post_sale_stock', 'return': 'post_return_stock'}.get(event['kind'], 'post_stock_state')
            try:
                result = stock._sales_stock_rpc(action, event=event)
                moves = result.get('movements')
                if (result.get('token') != event['token'] or result.get('state') != 'posted'
                        or type(result.get('reference')) is not int or not isinstance(moves, list)
                        or (event['kind'] in ('sale', 'return', 'cancel') and not moves)):
                    raise ValueError('invalid stock acknowledgement')
            except (requests.RequestException, UserError, ValueError) as exc:
                retry = central_unreachable(exc)
                attempts = int(data.get('attempts', 0)) + 1
                self._offline_write({
                    'sync_state': 'queued' if retry else 'attention',
                    'sync_json': dict(data, events=events, attempts=attempts, error=type(exc).__name__,
                                      central_unreachable=retry),
                    'sync_next_retry_at': fields.Datetime.now() + timedelta(minutes=min(60, attempts * 2)) if retry else False,
                })
                return
            envelope.update(reference=result['reference'], accepted_at=fields.Datetime.to_string(fields.Datetime.now()))
            if single:
                break
        data.pop('error', None)
        data.pop('central_unreachable', None)
        state = 'queued' if any(not envelope.get('reference') for envelope in events) else 'received'
        self._offline_write({'sync_json': dict(data, events=events), 'sync_state': state, 'sync_next_retry_at': False})


class SalesHeader(models.Model):
    _name = 'ab_sales_header'
    _inherit = ['ab_sales_header', 'ab_sales_outbox_mixin']

    @api.model
    def _local_stock_outbox_head(self, store):
        models_ = (self.sudo(), self.env['ab_sales_return_header'].sudo())
        domain = (fields.Domain('store_id', '=', store.id) & fields.Domain('sales_outbox_sequence', '>', 0)
                  & fields.Domain('sync_state', 'in', ['queued', 'attention']))
        heads = [model.search(domain, order='sales_outbox_sequence', limit=1) for model in models_]
        return min((doc for doc in heads if doc), key=lambda doc: doc.sales_outbox_sequence, default=None)

    @api.model
    def _drain_local_stock_outbox(self, store, destination, limit=50):
        """Only the oldest unacknowledged event can move, even on backoff."""
        for _attempt in range(limit):
            head = self._local_stock_outbox_head(store)
            if (not head or head.sync_state != 'queued' or
                    (head.sync_next_retry_at and head.sync_next_retry_at > fields.Datetime.now())):
                break
            seq = head.sales_outbox_sequence
            head._offline_send(destination, sequence=seq)
            unchanged = head.sales_outbox_sequence == seq
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return False
            if unchanged:
                break
        return True

    @api.model
    def _cron_offline_sales(self):
        inventory = self.env['ab_sales_inventory']
        if not inventory._offline_enabled():
            return
        client = inventory._sales_stock_client()
        if not client:
            return
        domain = fields.Domain('sync_state', '=', 'queued') & (
            fields.Domain('sync_next_retry_at', '=', False) | fields.Domain('sync_next_retry_at', '<=', fields.Datetime.now()))
        domain &= fields.Domain('sales_outbox_sequence', '=', 0)
        destination = inventory._offline_destination()
        self.env['ab_inventory_header']._send_sales_purchase_receipts(destination)
        stores = self.env['ab_store'].sudo().search(fields.Domain('sales_stock_epoch', '!=', False))
        for store in stores:
            if not self._drain_local_stock_outbox(store, destination):
                return
        for name, stock_field in (('ab_sales_header', 'sales_stock_sale'),
                                  ('ab_sales_return_header', 'sales_stock_return')):
            for doc in self.env[name].sudo().search(domain & fields.Domain(stock_field, '=', True), order='id', limit=50):
                if name == 'ab_sales_return_header' and doc._origin_sale().sync_state != 'received':
                    continue
                doc._offline_send(destination)
                if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                    return

    @api.model
    def action_sync_offline_sales(self):
        if not self.env.is_system():
            raise AccessError(_('Only system administrators can manage connections.'))
        self._schedule_sales_recovery()
        return True

    @api.model
    def _schedule_sales_recovery(self):
        self.env.ref('ab_sales.cron_offline_sales')._trigger()


class ReturnHeader(models.Model):
    _name = 'ab_sales_return_header'
    _inherit = ['ab_sales_return_header', 'ab_sales_outbox_mixin']


class SalesLine(models.Model):
    _inherit = 'ab_sales_line'

    stock_evidence_json = fields.Json(readonly=True, copy=False, groups='base.group_system')

    def _shortage_line_key(self, sale_token):
        return str(uuid5(UUID(sale_token), str(self.id)))
