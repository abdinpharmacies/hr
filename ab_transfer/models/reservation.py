from collections import defaultdict
from uuid import NAMESPACE_URL, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, UserError, ValidationError

from .inventory import RESERVATION_PREFIX
from .workflow import _key, _positive


class StockReservation(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def stock_reservation_available(self, store_id, session_token=False):
        store = self._return_store(store_id, session_token)
        try:
            result = self._transfer_rpc('stock_reservation_capability', store)
        except (AccessError, UserError):
            return False
        return result.get('version') == 1

    @api.model
    def submit_stock_reservation(self, store_id, key, lines, description='', session_token=False):
        store = self._return_store(store_id, session_token)
        key = _key(key)
        if (not isinstance(description, str) or len(description) > 4000
                or not isinstance(lines, list) or not 0 < len(lines) <= 100):
            raise ValidationError(_('Enter an available quantity for each selected batch.'))
        selected = {}
        for row in lines:
            if (not isinstance(row, dict) or set(row) != {'batch', 'pieces', 'receipt', 'move'}
                    or not _positive(row['batch']) or not _positive(row['pieces'])
                    or not ((row['receipt'] is False and row['move'] is False)
                            or (_positive(row['receipt']) and _positive(row['move'])))
                    or row['batch'] in selected):
                raise ValidationError(_('Enter an available quantity for each selected batch.'))
            selected[row['batch']] = row
        lines = [selected[batch] for batch in sorted(selected)]
        signature = dict(lines=lines, description=description)

        self._lock_stock_reservation_store(store)
        header = self._transfer_local_header(store, key)
        if header:
            if header.transfer_outbox.get('reservation') != signature:
                raise ValidationError(_('This reservation reference already belongs to a different selection.'))
            return self._finish_reservation_request(header, store, 'reserve')

        sources = self.env['ab_product_source'].sudo().search([
            ('res_id', 'in', list(selected)),
        ])
        products = self.env['ab_product'].browse(sources.product_id.ids)
        products.check_access('read')
        available = {row['source']: row['pieces']
                     for row in self.env['ab_sales_inventory']._sales_local_batches(store, products)}
        if any(row['pieces'] > available.get(row['batch'], 0) for row in lines):
            raise ValidationError(_('The selected batch does not have enough available stock.'))
        by_batch = {source.res_id: source for source in sources}
        by_receipt = defaultdict(dict)
        for row in lines:
            if row['receipt']:
                by_receipt[row['receipt']][row['move']] = row
        provenance = {}
        for receipt_id, requested in by_receipt.items():
            receipt, moves = self._return_source(store, receipt_id)
            by_move = {move.id: move for move in moves}
            limits = {row['id']: row['maximum'] for row in self._return_rows(
                store, receipt, moves, {mid: row['pieces'] for mid, row in requested.items()},
            )}
            if any(mid not in by_move or by_move[mid].source_id.res_id != row['batch']
                   or row['pieces'] > limits.get(mid, 0) for mid, row in requested.items()):
                raise ValidationError(_('Stock or return limits changed. Review the highlighted lines and adjust their quantities.'))
            if receipt.to_store_id:
                receipt_key = self._transfer_local(self._name).browse(receipt.res_id).transfer_uuid
                origin = ('issue', _key(receipt_key))
            else:
                value = str((receipt.sales_purchase_payload or {}).get('key') or '')
                if not value.isascii() or not value.isdigit() or len(value) > 10 or not _positive(int(value)):
                    raise ValidationError(_('This receipt is not available for return.'))
                origin = ('purchase', int(value))
            provenance.update({row['batch']: origin for row in requested.values()})
        payload = [dict(batch=row['batch'], pieces=row['pieces'],
                        receipt_kind=provenance.get(row['batch'], (False, False))[0],
                        receipt=provenance.get(row['batch'], (False, False))[1]) for row in lines]
        ref = f'{RESERVATION_PREFIX}{key}'
        header = self._transfer_local('ab_inventory_header').create(dict(
            transfer_key=key, header_ref=ref, store_id=store.id, to_store_id=store.id,
        ))
        self._transfer_local('ab_inventory').create([
            dict(header_id=header.id, header_ref=ref, res_id=header.id, store_id=store.id,
                 source_id=by_batch[row['batch']].id, qty=-row['pieces'], status='pending_store')
            for row in lines
        ])
        display = dict(
            key=key, reservation=True, status='reservation_queued', direction='outgoing', peer=store.name,
            name=f'RSV/{self._transfer_replica().db_serial}/{header.id}',
            lines=[dict(product=by_batch[row['batch']].product_id.display_name, batch=row['batch'],
                        pieces=row['pieces'], expiry=fields.Date.to_string(by_batch[row['batch']].exp_date))
                   for row in lines],
        )
        event = dict(self._stock_reservation_event(store, key, 'reserve'), lines=payload, description=description)
        header.write(dict(transfer_queued=True, transfer_outbox=dict(
            reservation=signature, event=event, display=display,
            destination=self.env['ab_sales_inventory']._offline_destination(),
        )))
        return self._finish_reservation_request(header, store, 'reserve')

    @api.model
    def act_stock_reservation(self, store_id, key, action, session_token=False):
        store = self._return_store(store_id, session_token)
        if action not in ('reserve', 'cancel_reservation'):
            raise ValidationError(_('Invalid stock transfer request.'))
        self._lock_stock_reservation_store(store)
        key = _key(key)
        header = self._transfer_local_header(store, key)
        if not header or not header.transfer_outbox.get('reservation'):
            raise AccessError(_('This reservation is not available to this store.'))
        queue = header.transfer_outbox
        if (action == 'cancel_reservation' and not header.transfer_queued
                and queue['display']['status'] == 'reserved'):
            display = dict(queue['display'], status='reservation_cancel_queued')
            header.write(dict(transfer_queued=True, transfer_outbox=dict(
                queue, event=self._stock_reservation_event(store, key, action), display=display,
            )))
        return self._finish_reservation_request(header, store, action)

    @api.model
    def _lock_stock_reservation_store(self, store):
        try:
            store._sales_ledger_lock()
        except LockError as exc:
            raise ConcurrencyError(str(exc)) from exc

    @api.model
    def _stock_reservation_event(self, store, key, action):
        return dict(key=key, action=action,
                    token=str(uuid5(NAMESPACE_URL, f'ab-stock-reservation:{key}:{store.code}:{action}')))

    @api.model
    def _finish_reservation_request(self, header, store, action):
        result = {key: header.transfer_outbox['display'][key] for key in ('key', 'name', 'status')}
        if not header.transfer_queued or header.transfer_outbox['event']['action'] != action:
            return result
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()
        # Keep the original UUID and local hold if Central committed but the
        # acknowledgement did not arrive. The existing outbox retries it.
        self.env.cr.commit()
        try:
            with self.env.cr.savepoint():
                return self._transfer_deliver(header, store, action)
        except (AccessError, LockError, UserError, ValidationError):
            return result

    @api.model
    def _deliver_stock_reservation(self, header, store, queue):
        event = queue['event']
        result = self._transfer_rpc('post_stock_reservation', store, event=event)
        status = result.get('state')
        expected = ('reserved', 'refused') if event['action'] == 'reserve' else ('cancelled', 'used')
        if (status not in expected or result.get('key') != event['key'] or result.get('token') != event['token']
                or result.get('store') != store.code):
            raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
        moves = self._transfer_local('ab_inventory').search([
            ('header_id', '=', header.id), ('store_id', '=', store.id), ('header_ref', '=', header.header_ref),
        ])
        if status == 'reserved':
            moves.write({'status': 'saved'})
        elif status in ('cancelled', 'refused'):
            moves.write({'status': 'cancelled'})
        status = {'refused': 'rejected', 'used': 'reservation_used'}.get(status, status)
        display = dict(queue['display'], status=status)
        header.write(dict(transfer_queued=False, transfer_outbox=dict(queue, display=display)))
        return {key: display[key] for key in ('key', 'name', 'status')}
