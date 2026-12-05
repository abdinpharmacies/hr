"""An invoice is its own durable outbox. Receiving a report never posts stock."""
from datetime import timedelta
from uuid import UUID, uuid4, uuid5

import requests
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class SalesOutbox(models.AbstractModel):
    _name = 'ab_sales_outbox_mixin'
    _description = 'Branch document delivery'

    sync_state = fields.Selection([('draft', 'Local draft'), ('queued', 'Queued'),
        ('received', 'Received'), ('attention', 'Needs attention')], readonly=True, copy=False, index=True)
    sync_next_retry_at = fields.Datetime(readonly=True, copy=False, index=True)
    sync_json = fields.Json(readonly=True, copy=False, groups='base.group_system')

    def _offline_write(self, vals):
        """Delegate to the native engine's guarded write for outbox columns only."""
        assert set(vals) <= {'sync_state', 'sync_json', 'sync_next_retry_at'}
        self.sudo().write(vals)

    def _offline_event(self, kind, amount, parent=None):
        self.ensure_one()
        if not self.sync_state:
            return
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset(['sync_json'])
        data = dict(self.sudo().sync_json or {})
        events = list(data.get('events', []))
        if any(e['payload']['kind'] == kind for e in events):
            return
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('ab_central_branch_connection.url') and params.get_param('ab_central_branch_connection.database'):
            data.setdefault('destination', self.env['ab_sales_inventory']._offline_destination())
        lines = []
        if kind in ('sale', 'return'):
            for line in self.line_ids:
                if kind == 'return' and line.qty <= 0:
                    continue
                row = {'line': line.id, 'product': line.product_id.code, 'qty': line.qty,
                       'unit': line.uom_id.with_context(lang='en_US').name, 'factor': line.uom_id.factor}
                if kind == 'sale':
                    row.update(price=line.sell_price, stock=line.sudo().stock_evidence_json or {})
                else:
                    row['original_line'] = line.native_origin_line_id.id
                lines.append(row)
        event = {'token': str(uuid4()), 'version': 1, 'origin': origin, 'store': self.store_id.code,
                 'document': self.id, 'kind': kind, 'occurred_at': fields.Datetime.to_string(fields.Datetime.now()),
                 'amount': amount, 'lines': lines, 'parent': parent or (events[0]['payload']['token'] if events else None)}
        if kind == 'sale':
            event.update(totals=self.native_totals, client_token=self.pos_client_token)
        if kind == 'cancel':
            event['reason'] = self.native_cancel_reason
        events.append({'payload': event})
        self._offline_write({'sync_json': dict(data, events=events), 'sync_state': 'queued', 'sync_next_retry_at': False})

    def _offline_send(self, client, destination):
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        data = dict(self.sudo().sync_json or {})
        events = data.get('events', [])
        if not events or self.sync_state != 'queued':
            return
        if data.get('destination', destination) != destination:
            self._offline_write({'sync_state': 'attention'})
            return
        data['destination'] = destination
        for envelope in events:
            if envelope.get('reference'):
                continue
            payload = envelope['payload']
            if payload['origin'] != client.origin:
                self._offline_write({'sync_state': 'attention'})
                return
            try:
                result = client.request('sales_receipt', {'event': payload})
                if result.get('token') != payload['token'] or result.get('state') != 'received' or type(result.get('reference')) is not int:
                    raise ValueError('invalid receipt')
            except (requests.RequestException, UserError, ValueError) as error:
                attempts = data.get('attempts', 0) + 1
                data.update(attempts=attempts, error=type(error).__name__)
                self._offline_write({'sync_json': data, 'sync_next_retry_at':
                    fields.Datetime.now() + timedelta(minutes=min(60, 2 ** min(attempts, 6)))})
                return
            envelope['reference'] = result['reference']
            envelope['accepted_at'] = fields.Datetime.to_string(fields.Datetime.now())
        data.pop('error', None)
        self._offline_write({'sync_json': data, 'sync_state': 'received', 'sync_next_retry_at': False})


class SalesHeader(models.Model):
    _name = 'ab_sales_header'
    _inherit = ['ab_sales_header', 'ab_sales_outbox_mixin']

    @api.model
    def _cron_offline_sales(self):
        inventory = self.env['ab_sales_inventory']
        if not inventory._offline_enabled():
            return
        client = inventory._offline_client()
        if not client:
            return
        domain = fields.Domain('sync_state', '=', 'queued') & (
            fields.Domain('sync_next_retry_at', '=', False) | fields.Domain('sync_next_retry_at', '<=', fields.Datetime.now()))
        destination = inventory._offline_destination()
        if not self.sudo().search_count(domain, limit=1) and not self.env['ab_sales_return_header'].sudo().search_count(domain, limit=1):
            return
        # An inventory-only Central must receive no customer bill payloads.
        try:
            capabilities = client.request('connection', {})
        except (requests.RequestException, UserError, ValueError):
            return
        if 'sales_receipt' not in (capabilities.get('sales_actions') or []):
            return
        for name in ('ab_sales_header', 'ab_sales_return_header'):
            for doc in self.env[name].sudo().with_context(active_test=False).search(domain, order='id', limit=50):
                if name == 'ab_sales_return_header' and doc.native_origin_id.sync_state != 'received':
                    continue
                doc._offline_send(client, destination)
                if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                    return

    @api.model
    def action_sync_offline_sales(self):
        if not self.env.is_system():
            raise AccessError(_('Only system administrators can manage connections.'))
        self.env.ref('ab_sales.cron_offline_sales')._trigger()
        self.env.ref('ab_sales.ir_cron_update_balance_default_sales_store')._trigger()
        return True


class ReturnHeader(models.Model):
    _name = 'ab_sales_return_header'
    _inherit = ['ab_sales_return_header', 'ab_sales_outbox_mixin']


class SalesLine(models.Model):
    _inherit = 'ab_sales_line'

    stock_evidence_json = fields.Json(readonly=True, copy=False, groups='base.group_system')

    def _shortage_line_key(self, sale_token):
        return str(uuid5(UUID(sale_token), str(self.id)))
