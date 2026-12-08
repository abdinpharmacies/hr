"""Explicit Branch cutover and ordered local stock event numbering."""
from hashlib import sha256
import json

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


_LOCAL_STOCK_WRITE = object()
_AUTHORITY_FIELDS = {'sales_stock_epoch', 'sales_stock_destination', 'sales_stock_event_sequence'}


class Store(models.Model):
    _inherit = 'ab_store'

    sales_stock_epoch = fields.Char(readonly=True, copy=False, groups='base.group_system')
    sales_stock_destination = fields.Char(readonly=True, copy=False, groups='base.group_system')
    sales_stock_event_sequence = fields.Integer(readonly=True, copy=False, groups='base.group_system')

    def write(self, vals):
        if _AUTHORITY_FIELDS & vals.keys() and self.env.context.get('_local_stock_write') is not _LOCAL_STOCK_WRITE:
            raise AccessError(self.env._('Only system administrators can manage connections.'))
        return super().write(vals)

    def _get_allowed_replication_override_write_fields(self, policy):
        allowed = super()._get_allowed_replication_override_write_fields(policy)
        if self.env.su and self.env.context.get('_local_stock_write') is _LOCAL_STOCK_WRITE:
            return allowed | _AUTHORITY_FIELDS
        return allowed

    def _write_local_stock_authority(self, vals):
        assert set(vals) <= _AUTHORITY_FIELDS
        return self.sudo().with_context(_local_stock_write=_LOCAL_STOCK_WRITE).write(vals)

    def action_activate_local_sales_stock(self):
        self.ensure_one()
        if not self.env.is_system():
            raise AccessError(self.env._('Only system administrators can manage connections.'))
        ledger = self.env['ab_sales_inventory']
        store = ledger._sales_stock_operator(self)
        store._sales_ledger_lock()
        destination = ledger._offline_destination()
        if store.sales_stock_epoch:
            ledger._check_local_stock_authority(store)
            return True
        at_store = fields.Domain('store_id', '=', store.id)
        pending = at_store & fields.Domain('sync_state', 'in', ['queued', 'attention', 'waiting_stock'])
        receipts = self.env['ab_inventory_header'].sudo()
        receipt_open = fields.Domain('sales_purchase_state', 'in', ['queued', 'attention'])
        if 'transfer_queued' in receipts._fields:
            receipt_open |= fields.Domain('transfer_queued', '=', True)
        moves = self.env['ab_inventory'].sudo()
        if (self.env['ab_sales_header'].sudo().search_count(
                pending & fields.Domain('sales_stock_sale', '=', True), limit=1)
                or self.env['ab_sales_return_header'].sudo().search_count(
                    pending & fields.Domain('sales_stock_return', '=', True), limit=1)
                or receipts.search_count(at_store & receipt_open, limit=1)
                or moves.search_count(at_store & fields.Domain('status', '=', 'pending_store'), limit=1)):
            raise UserError(self.env._('Resolve outstanding stock operations before activating local stock.'))
        grouped = moves._read_group(at_store & fields.Domain('status', '=', 'saved'), ['source_id'], ['qty:sum'])
        if any(not source.res_id for source, count in grouped if count):
            raise UserError(self.env._('Map all saved stock batches before activating local stock.'))
        digest = sha256(json.dumps(sorted((source.res_id, count) for source, count in grouped if count)).encode()).hexdigest()
        try:
            result = ledger._sales_stock_rpc('activate_local_sales_stock', store=store.code, baseline=digest)
        except requests.RequestException as exc:
            raise UserError(self.env._('Central could not confirm local stock ownership.')) from exc
        if result.get('store') != store.code:
            raise ValidationError(self.env._('Invalid Central sales stock response.'))
        if result.get('state') == 'mismatch':
            raise UserError(self.env._('Reconcile the local and Central opening balances before activating local stock.'))
        if result.get('state') != 'active' or not result.get('epoch'):
            raise UserError(self.env._('Resolve outstanding stock operations before activating local stock.'))
        store._write_local_stock_authority({
            'sales_stock_epoch': result['epoch'], 'sales_stock_destination': destination,
            'sales_stock_event_sequence': 0,
        })
        return True

    def action_retry_local_stock_sync(self):
        self.ensure_one()
        if not self.env.is_system():
            raise AccessError(self.env._('Only system administrators can manage connections.'))
        ledger = self.env['ab_sales_inventory']
        store = ledger._sales_stock_operator(self)
        if not store.sales_stock_epoch or store.sales_stock_destination != ledger._offline_destination():
            raise AccessError(self.env._('The Central destination has changed. Restore it before reconciling.'))
        head = self.env['ab_sales_header']._local_stock_outbox_head(store)
        if head and head.sync_state == 'attention':
            head._offline_write({'sync_state': 'queued', 'sync_next_retry_at': False})
        store._schedule_sales_stock_delivery()
        return True

    def _uses_sales_stock_worker(self):
        return False

    def _schedule_sales_stock_delivery(self):
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()


class LocalStockInventory(models.Model):
    _inherit = 'ab_sales_inventory'

    @api.model
    def _check_local_stock_authority(self, store):
        store = store.sudo()
        if not store.sales_stock_epoch:
            return False
        if store.sales_stock_destination != self._offline_destination():
            raise AccessError(self.env._('The Central destination has changed. Restore it before reconciling.'))
        blocked = (fields.Domain('store_id', '=', store.id) & fields.Domain('sales_outbox_sequence', '>', 0)
                   & fields.Domain('sync_state', '=', 'attention'))
        if any(self.env[model].sudo().search_count(blocked, limit=1)
               for model in ('ab_sales_header', 'ab_sales_return_header')):
            raise UserError(self.env._('Resolve the stock synchronization error before posting more stock.'))
        return True

    @api.model
    def _number_local_stock_events(self, store, events, settlement=False):
        """Call only while holding the store ledger lock, in the posting transaction."""
        if settlement:
            # Financial events do not move stock. Keep their replay order,
            # but let the delivery worker enforce the destination and retry.
            assert all(e['payload']['kind'] in ('payment', 'refund') and not e['payload']['lines'] for e in events)
            active = store.sudo().sales_stock_epoch
        else:
            active = self._check_local_stock_authority(store)
        if not active:
            return events
        secured = store.sudo()
        seq = secured.sales_stock_event_sequence
        numbered = []
        for envelope in events:
            seq += 1
            event = envelope['payload']
            # Use the transaction's business date for expiry at replay time,
            # not the date Central happens to receive the movement.
            numbered.append(dict(envelope, payload=dict(
                event, stock_epoch=secured.sales_stock_epoch, stock_sequence=seq,
                stock_date=fields.Date.to_string(fields.Date.context_today(
                    self, fields.Datetime.to_datetime(event['occurred_at']))),
            )))
        secured._write_local_stock_authority({'sales_stock_event_sequence': seq})
        store._schedule_sales_stock_delivery()
        return numbered
