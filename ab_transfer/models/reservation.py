from collections import defaultdict
from uuid import NAMESPACE_URL, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity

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
    def receive_pending_reservation_release(self, store_id, header_id, batch_id, revision, reservations,
                                            session_token=False):
        return self._decide_pending_reservation_release(store_id, header_id, batch_id, revision, reservations, session_token)

    @api.model
    def reject_pending_reservation_release(self, store_id, header_id, batch_id, revision, reservations, reason,
                                           session_token=False):
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise ValidationError(_('Invalid pending stock request.'))
        return self._decide_pending_reservation_release(store_id, header_id, batch_id, revision, reservations,
                                                        session_token, reason=reason.strip())

    @api.model
    def _decide_pending_reservation_release(self, store_id, header_id, batch_id, revision, reservations,
                                            session_token, reason=None):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('receive'):
            raise AccessError(_('This transfer action is not permitted.'))
        if (not _positive(header_id) or not _positive(batch_id) or not isinstance(revision, str)
                or len(revision) != 64 or any(char not in '0123456789abcdef' for char in revision)
                or not isinstance(reservations, dict) or not 0 < len(reservations) <= 100):
            raise ValidationError(_('Invalid pending stock request.'))
        try:
            expected = {_key(key): stock_piece_quantity(qty) for key, qty in reservations.items()}
            # The displayed Central release snapshot supplies the protocol total.
            # No quantity is entered or attested by the operator in this request.
            pieces = stock_piece_quantity(sum(expected.values()))
        except ValueError:
            raise ValidationError(_('Invalid pending stock request.')) from None
        if len(expected) != len(reservations) or any(qty <= 0 for qty in expected.values()):
            raise ValidationError(_('Invalid pending stock request.'))

        store = self.env['ab_sales_inventory']._sales_stock_scope(store)
        payload = dict(header_id=header_id, batch_id=batch_id, revision=revision, pieces=stock_piece_payload(pieces),
                       reservations={key: stock_piece_payload(qty) for key, qty in expected.items()},
                       operator=rights.get('receiver') or self.env.user.display_name)
        if reason:
            result = self._transfer_rpc('reject_branch_reservation_release', store, reason=reason, **payload)
            state = result.get('state')
            if (state not in ('rejected', 'changed') or result.get('store') != store.code or result.get('header_id') != header_id
                    or result.get('batch_id') != batch_id or result.get('revision') != revision):
                raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
            return {'state': state}

        self._lock_stock_reservation_store(store)
        destination = self.env['ab_sales_inventory']._offline_destination()
        headers = self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', store.id), ('transfer_key', 'in', list(expected)),
            ('header_ref', '=like', RESERVATION_PREFIX + '%'), ('transfer_queued', '=', False),
        ]).filtered(lambda header: header.transfer_outbox.get('destination') == destination
                    and header.transfer_outbox.get('display', {}).get('status')
                    in ('reserved', 'reservation_used', 'reservation_released'))
        debits = self._transfer_local('ab_inventory').search([
            ('store_id', '=', store.id), ('header_id', 'in', headers.ids),
            ('source_id.res_id', '=', batch_id), ('status', '=', 'saved'), ('qty', '<', 0),
        ])
        keys_by_header = {header.id: header.transfer_key for header in headers}
        held = defaultdict(int)
        for debit in debits:
            held[keys_by_header[debit.header_id]] -= stock_piece_quantity(debit.qty)
        if any(held[key] < qty for key, qty in expected.items()):
            raise ValidationError(_('This reservation does not have a matching Branch stock hold.'))
        result = self._transfer_rpc('save_branch_reservation_release', store, **payload)
        totals = result.get('totals')
        if (result.get('state') != 'saved' or result.get('store') != store.code or result.get('header_id') != header_id
                or result.get('batch_id') != batch_id or result.get('revision') != revision
                or not isinstance(totals, dict) or set(totals) != set(expected)
                or any(not isinstance(amounts, dict) or set(amounts) != {str(batch_id)} for amounts in totals.values())):
            raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
        self._apply_reservation_release_totals(store, headers, totals)
        return {'state': 'saved'}

    @api.model
    def _sync_reservation_releases(self, store):
        headers = self._transfer_local('ab_inventory_header')
        domain = [
            ('store_id', '=', store.id), ('header_ref', '=like', RESERVATION_PREFIX + '%'),
            ('transfer_queued', '=', False),
        ]
        pos = 0
        destination = self.env['ab_sales_inventory']._offline_destination()
        while True:
            page = headers.search(domain + [('id', '>', pos)], order='id', limit=100)
            if not page:
                break
            pos = page[-1].id
            active = page.filtered(lambda header: header.transfer_outbox.get('destination') == destination
                                   and header.transfer_outbox.get('display', {}).get('status')
                                   in ('reserved', 'reservation_used'))
            if not active:
                continue
            try:
                response = self._transfer_rpc('stock_reservation_release_totals', store, keys=active.mapped('transfer_key'))
            except (AccessError, UserError):
                return
            totals = response.get('totals')
            if not isinstance(totals, dict) or set(totals) - set(active.mapped('transfer_key')):
                raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
            if not totals:
                continue
            store._sales_ledger_lock()
            self._apply_reservation_release_totals(store, active, totals)

    @api.model
    def _apply_reservation_release_totals(self, store, active, totals):
        active.invalidate_recordset(['transfer_outbox', 'transfer_queued'])
        inventory = self._transfer_local('ab_inventory')
        moves = inventory.search([
            ('header_id', 'in', active.ids), ('store_id', '=', store.id), ('status', '=', 'saved'),
        ]).grouped('header_id')
        for header in active:
            if header.transfer_queued or header.transfer_key not in totals:
                continue
            by_batch = totals[header.transfer_key]
            if not isinstance(by_batch, dict):
                raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
            ledger = moves.get(header.id, inventory)
            negative = {str(move.source_id.res_id): move for move in ledger if move.qty < 0}
            already = defaultdict(int)
            for move in ledger.filtered(lambda line: line.qty > 0):
                already[str(move.source_id.res_id)] += stock_piece_quantity(move.qty)
            values = []
            for batch, qty in by_batch.items():
                debit = negative.get(batch)
                try:
                    qty = stock_piece_quantity(qty)
                except ValueError:
                    raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.')) from None
                if not debit or qty <= 0 or qty > -stock_piece_quantity(debit.qty) or qty < already[batch]:
                    raise ValidationError(_('Invalid transfer acknowledgement. Retry the original request.'))
                if qty != already[batch]:
                    values.append(dict(header_id=header.id, header_ref=header.header_ref, res_id=header.id,
                                       store_id=store.id, source_id=debit.source_id.id, status='saved',
                                       qty=stock_piece_payload(qty - already[batch])))
                    already[batch] = qty
            if not values:
                continue
            inventory.create(values)
            queue = header.transfer_outbox
            display = queue['display']
            lines = [dict(line, released=stock_piece_payload(already[str(line['batch'])])) for line in display['lines']]
            status = 'reservation_released' if all(line['released'] == line['pieces'] for line in lines) else display['status']
            header.write({'transfer_outbox': dict(queue, display=dict(display, lines=lines, status=status))})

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
