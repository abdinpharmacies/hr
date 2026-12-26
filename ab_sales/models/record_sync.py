"""Delivery of committed documents and saved inventory through separate paths."""
import logging

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload

from .offline_sales import central_unreachable
from .reporting_fields import sales_reporting_payload


_PROTOCOL = 'branch-record-1'
_MODELS = {'ab_sales_header': ('sale', 'sales_stock_sale'),
           'ab_sales_return_header': ('return', 'sales_stock_return')}
_LINE_MODELS = ('ab_sales_line', 'ab_sales_return_line')
_logger = logging.getLogger(__name__)


def _record_retryable(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        status = exc.response.status_code
        return status in (408, 409, 425, 429) or 500 <= status < 600
    return central_unreachable(exc)


class Store(models.Model):
    _inherit = 'ab_store'

    def _pin_record_sync_destination(self):
        self.ensure_one()
        destination = self.env['ab_sales_inventory']._offline_destination()
        previous = self.sudo().sales_stock_destination
        if previous and previous != destination:
            raise ValidationError(_('The Central destination has changed. Restore it before reconciling.'))
        if not previous:
            self._write_local_stock_authority({'sales_stock_destination': destination})
        return destination

    def _record_sync_replica(self):
        self.ensure_one()
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or self not in replica.allowed_sales_store_ids:
            raise AccessError(_('This store is unavailable for native sales.'))
        if self.sudo().sales_stock_destination != inventory._offline_destination():
            raise ValidationError(_('The Central destination has changed. Restore it before reconciling.'))
        return replica

    def _schedule_record_inventory_delivery(self):
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()

    def _deliver_record_inventory(self, limit=100, *, manual=False):
        self.ensure_one()
        moves = self.env['ab_inventory'].sudo().search([
            ('store_id', '=', self.id), ('status', '=', 'saved'), ('sync_state', 'in', ['queued', 'attention']),
            ('model_ref', 'in', _LINE_MODELS),
        ], order='id', limit=limit)
        if not moves:
            return 'done'
        moves.lock_for_update(allow_referencing=True)
        moves.invalidate_recordset(['sync_state'])
        moves = moves.filtered(lambda move: move.sync_state in ('queued', 'attention'))
        if not manual:
            blocked = next((index for index, move in enumerate(moves) if move.sync_state == 'attention'), None)
            if blocked is not None:
                moves = moves[:blocked]
                if not moves:
                    return 'attention'
        if not moves:
            return 'done'
        try:
            replica = self._record_sync_replica()
            lines = {}
            for model in _LINE_MODELS:
                line_ids = moves.filtered(lambda move: move.model_ref == model).mapped('res_id')
                lines.update({(model, line.id): line for line in self.env[model].sudo().browse(line_ids).exists()})
            payload = []
            for move in moves:
                line = lines.get((move.model_ref, move.res_id))
                if (not line or line.header_id.store_id != self or not line.header_id.posted_at
                        or not move.source_id.res_id):
                    raise ValidationError(_('The original sale has no verified stock history.'))
                payload.append(dict(res_id=move.id, model_ref=move.model_ref, line=line.id,
                                    source=move.source_id.res_id, qty=stock_piece_payload(move.qty)))
                version = move._sales_batch_revision()
                if version != 1:
                    payload[-1]['batch_revision'] = version
            result = self.env['ab_sales_inventory']._branch_sync_rpc(
                'inventory.post', self.id, dict(db_serial=replica.db_serial, rows=payload),
            )
            if result.get('db_serial') != replica.db_serial:
                raise ValidationError(_('Invalid Central sales stock response.'))
            if result.get('state') == 'waiting_document':
                moves._set_movement_sync_state('queued')
                return 'retry'
            if result.get('state') != 'received' or result.get('res_ids') != sorted(moves.ids):
                raise ValidationError(_('Invalid Central sales stock response.'))
        except (requests.RequestException, UserError) as exc:
            if _record_retryable(exc):
                moves._set_movement_sync_state('queued')
                return 'retry'
            _logger.warning('Branch inventory delivery for %s rejected: %s', self.code, type(exc).__name__)
            moves._set_movement_sync_state('attention')
            return 'attention'
        moves._set_movement_sync_state('received')
        return 'more' if len(moves) == limit else 'done'


class RecordDelivery(models.AbstractModel):
    _inherit = 'ab_sales_outbox_mixin'

    def _posted_sale_totals(self):
        self.ensure_one()
        if not self.posted_at:
            raise ValidationError(_('The original sale has no verified stock history.'))
        return {'total_bill': self.posted_gross_amount, 'total_bill_net': self.posted_net_amount}

    def _posted_sync_amount(self):
        self.ensure_one()
        if not self.posted_at:
            raise ValidationError(_('The original sale has no verified stock history.'))
        return self.posted_net_amount if self._name == 'ab_sales_header' else self.posted_refund_amount

    def _posted_return_lines(self):
        self.ensure_one()
        return [dict(qty=line.qty, factor=line.posted_unit_factor, original_line=line.sale_line_id)
                for line in self.line_ids if line.posted_unit_factor > 0]

    def _schedule_record_delivery(self):
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()

    def _record_document_payload(self, serial):
        self.ensure_one()
        if not self.posted_at:
            raise ValidationError(_('The original sale has no verified stock history.'))
        kind, _flag = _MODELS[self._name]
        sale = kind == 'sale'
        rows = []
        for line in self.line_ids.sudo().sorted('id'):
            if sale:
                facts = line.stock_evidence_json
                if not facts or not {'product', 'unit', 'factor', 'price', 'net_amount'} <= facts.keys():
                    raise ValidationError(_('The original sale has no verified stock history.'))
                rows.append(dict({key: facts[key] for key in ('product', 'unit', 'factor', 'price', 'net_amount')},
                                 res_id=line.id, qty=line.qty, original=False))
            elif line.qty:
                if not line.posted_product_code or not line.posted_unit or line.posted_unit_factor <= 0:
                    raise ValidationError(_('The original sale has no verified stock history.'))
                rows.append(dict(res_id=line.id, qty=line.qty, original=line.sale_line_id,
                                 product=line.posted_product_code, unit=line.posted_unit, factor=line.posted_unit_factor,
                                 price=line.sell_price))
            else:
                continue
            reporting = sales_reporting_payload(line)
            if reporting:
                rows[-1]['reporting'] = reporting
        return dict(schema=_PROTOCOL, db_serial=serial, kind=kind, res_id=self.id,
                    posted_at=fields.Datetime.to_string(self.posted_at), amount=self._posted_sync_amount(),
                    original=False if sale else self.origin_header_id,
                    is_delivery=bool(self.is_delivery) if sale else False, lines=rows,
                    reporting=sales_reporting_payload(self.sudo()))

    def _deliver_record_document(self):
        self.ensure_one()
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        if self.sync_state != 'queued' or not self.posted_at:
            return 'done'
        try:
            replica = self.store_id._record_sync_replica()
            body = self._record_document_payload(replica.db_serial)
            result = self.env['ab_sales_inventory']._branch_sync_rpc(f'{body["kind"]}.submit', self.store_id.id, body)
            reference = dict(kind=body['kind'], db_serial=replica.db_serial, res_id=self.id)
            if result == dict(reference, state='waiting_document'):
                return 'retry'
            if result != dict(reference, state='received'):
                raise ValidationError(_('Invalid Central sales stock response.'))
        except (requests.RequestException, UserError) as exc:
            if _record_retryable(exc):
                return 'retry'
            _logger.warning('Branch %s %s delivery rejected: %s', self._name, self.id, type(exc).__name__)
            self._offline_write({'sync_state': 'attention'})
            return 'attention'
        self._offline_write({'sync_state': 'received', 'sync_next_retry_at': False})
        return 'done'

    @api.model
    def _deliver_due_record_sync(self, *, manual=False):
        inventory = self.env['ab_sales_inventory']
        replica = inventory._offline_replica()
        if not inventory._offline_enabled() or not replica.active or not inventory._sales_stock_client():
            return
        stores = replica.allowed_sales_store_ids
        # A posted timestamp is set only by the record workflow; old rows
        # without verified facts must never be selected for delivery.
        for name, (_kind, flag) in _MODELS.items():
            candidates = self.env[name].sudo().search([
                ('store_id', 'in', stores.ids), (flag, '=', True), ('posted_at', '!=', False),
                ('sync_state', 'in', ['queued', 'attention'] if manual else ['queued']),
            ], order='id', limit=50)
            for doc in candidates:
                try:
                    if manual and doc.sync_state == 'attention':
                        doc._offline_write({'sync_state': 'queued'})
                    doc._deliver_record_document()
                except LockError:
                    continue
                if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                    return
        for store in stores:
            try:
                store._deliver_record_inventory(manual=manual)
            except (LockError, requests.RequestException, UserError) as exc:
                _logger.warning('Branch inventory recovery for %s deferred: %s', store.code, type(exc).__name__)
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return

    @api.model
    def _record_sync_counts(self, stores):
        counts = {'queued': 0, 'received': 0, 'attention': 0}
        models = list(_MODELS) + ['ab_inventory', 'ab_sales_cashier_header']
        for name in models:
            if name not in self.env.registry or 'sync_state' not in self.env[name]._fields:
                continue
            domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('sync_state', 'in', list(counts))
            if name in _MODELS:
                domain &= fields.Domain('posted_at', '!=', False)
            if name == 'ab_inventory':
                domain &= fields.Domain('status', '=', 'saved')
            elif name == 'ab_sales_cashier_header':
                domain &= fields.Domain('state', '=', 'posted')
            for state, total in self.env[name].sudo()._read_group(domain, ['sync_state'], ['__count']):
                counts[state] += total
        return counts
