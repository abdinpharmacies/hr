from collections import defaultdict
from math import isfinite
from uuid import NAMESPACE_URL, uuid4, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, LockError, UserError, ValidationError

from .inventory import RESERVATION_PREFIX
from .workflow import _key, _positive


class ReceiptReturn(models.Model):
    _inherit = 'ab_transfer_header'

    @api.model
    def _return_store(self, store_id, session_token):
        store, rights = self._transfer_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(_('Transfer dispatch permission is required.'))
        return self.env['ab_sales_inventory']._sales_stock_scope(store)

    @api.model
    def _return_destination(self, store):
        code = self.env['ir.config_parameter'].sudo().get_param(f'ab_transfer.return_destination.{store.code}')
        target = self.env['ab_store'].sudo().search([
            ('code', '=', code), ('id', '!=', store.id), ('company_id', '=', store.company_id.id),
            ('active', '=', True), ('allow_transfer', '=', True),
        ], limit=2) if code else self.env['ab_store']
        if len(target) != 1:
            raise UserError(_('Configure the Central return destination for this store.'))
        return target

    @api.model
    def _return_receipt_domain(self, store):
        return (fields.Domain('store_id', '=', store.id)
                & (fields.Domain('sales_purchase_state', '=', 'received')
                   | (fields.Domain('model_ref', '=', self._name)
                      & fields.Domain('to_store_id', '=', store.id))))

    @api.model
    def _return_receipt_moves(self, receipts, store):
        # The ledger header reference on ab_inventory is an integer field.
        return self._transfer_local('ab_inventory').search([
            ('header_id', 'in', receipts.ids), ('store_id', '=', store.id),
            ('status', '=', 'saved'), ('qty', '>', 0),
        ], order='id').grouped('header_id')

    @api.model
    def _return_receipt_documents(self, receipts):
        ids = receipts.filtered('to_store_id').mapped('res_id')
        return {doc.id: doc for doc in self._transfer_local(self._name).browse([doc_id for doc_id in ids if doc_id]).exists()}

    @api.model
    def _return_receipt_info(self, receipt, moves, documents):
        destination = receipt.to_store_id
        if destination:
            doc = documents.get(receipt.res_id)
            if not doc or not doc.is_incoming_copy or doc.to_store_id != destination or doc.status != 'saved':
                return False
            number, kind = doc.name, 'issue'
        else:
            number, kind = (receipt.sales_purchase_payload or {}).get('invoice'), 'purchase'
        return dict(id=receipt.id, kind=kind, number=number or '', store=receipt.store_id.display_name,
                    date=fields.Date.to_string(fields.Datetime.context_timestamp(self, moves[0].create_date).date()))

    @api.model
    def return_receipt_search(self, store_id, number='', date_from=False, date_to=False, before=0, session_token=False):
        store = self._return_store(store_id, session_token)
        if not isinstance(number, str) or len(number) > 128 or (before and not _positive(before)):
            raise ValidationError(_('Invalid receipt search.'))
        try:
            start, end = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid receipt search.')) from None
        if start and end and start > end:
            raise ValidationError(_('Invalid receipt search.'))
        number = number.strip().casefold()
        domain = self._return_receipt_domain(store)
        if before:
            domain &= fields.Domain('id', '<', before)
        receipts = self._transfer_local('ab_inventory_header')
        # Bound each scan even when the business number is stored in the historical JSON payload.
        candidates = receipts.search(domain, order='id desc', limit=250)
        moves_by_header = self._return_receipt_moves(candidates, store)
        documents = self._return_receipt_documents(candidates)
        rows = []
        for receipt in candidates:
            moves = moves_by_header.get(receipt.id)
            if not moves:
                continue
            info = self._return_receipt_info(receipt, moves, documents)
            if info and (not number or number == info['number'].casefold()):
                receipt_date = fields.Date.to_date(info['date'])
                if (start and receipt_date < start) or (end and receipt_date > end):
                    continue
                rows.append(info)
                if len(rows) == 50:
                    return dict(rows=rows, next=receipt.id)
        return dict(rows=rows, next=candidates[-1].id if len(candidates) == 250 else 0)

    @api.model
    def _return_source(self, store, receipt_id):
        if not _positive(receipt_id):
            raise ValidationError(_('Invalid receipt reference.'))
        receipt = self._transfer_local('ab_inventory_header').search(
            self._return_receipt_domain(store) & fields.Domain('id', '=', receipt_id), limit=1)
        moves = self._return_receipt_moves(receipt, store).get(receipt_id) if receipt else False
        if not moves or not self._return_receipt_info(receipt, moves, self._return_receipt_documents(receipt)):
            raise AccessError(_('This receipt is not available for return.'))
        self.env['ab_product'].browse(moves.product_id.ids).check_access('read')
        return receipt, moves

    @api.model
    def _return_allocations(self, receipt):
        headers = self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', receipt.store_id.id), ('to_store_id', '!=', False), ('transfer_key', '!=', False),
        ])
        allocations = {}
        reservations = {}
        for header in headers:
            queue = header.transfer_outbox or {}
            selected = (queue.get('reservation') or {}).get('lines', [])
            by_batch = {row['batch']: row['move'] for row in selected if row['receipt'] == receipt.id}
            if by_batch:
                reservations[header.id] = by_batch
            origin = queue.get('receipt_return', {})
            if origin.get('receipt_id') == receipt.id:
                allocations.update(origin['allocations'])
        totals = defaultdict(lambda: defaultdict(int))
        if allocations:
            lines = self._transfer_local('ab_transfer_line').search([('line_uuid', 'in', list(allocations))])
            origin_by_line = {line.id: allocations[line.line_uuid] for line in lines}
            moves = self._transfer_local('ab_inventory').search([
                ('store_id', '=', receipt.store_id.id), ('model_ref', '=', 'ab_transfer_line'),
                ('res_id', 'in', lines.ids), ('qty', '<', 0), ('status', 'in', ('saved', 'pending_store')),
            ])
            for move in moves:
                # A pending movement also covers dispatches whose Central acknowledgement is outstanding.
                totals[origin_by_line[move.res_id]][move.status] -= move.qty
        if reservations:
            moves = self._transfer_local('ab_inventory').search([
                ('header_id', 'in', list(reservations)), ('store_id', '=', receipt.store_id.id),
                ('status', 'in', ('saved', 'pending_store')),
            ])
            for move in moves:
                origin = reservations[move.header_id].get(move.source_id.res_id)
                if origin:
                    totals[origin][move.status] -= move.qty
        return totals

    @api.model
    def _return_units(self, move):
        return self._return_source_units(move.source_id)

    @api.model
    def _return_source_units(self, source):
        source = source.sudo()
        reference = source.sales_reference_per_piece
        category = source.uom_category_id or source.product_id.uom_category_id
        if (not isfinite(reference) or reference <= 0
                or not category.active or source.uom_id.category_id != category):
            return dict(units=[], default_unit_id=False)
        units = category.uom_ids.filtered(
            lambda unit: unit.active and isfinite(unit.factor) and unit.factor > 0
            and isfinite(unit.factor / reference) and unit.factor / reference > 0
        ).sorted('factor', reverse=True)
        return dict(units=[dict(id=unit.id, name=unit.display_name, pieces_per_unit=unit.factor / reference)
                           for unit in units], default_unit_id=units[:1].id or False)

    @api.model
    def _return_rows(self, store, receipt, moves, requested):
        cache = self.env['ab_sales_inventory']
        batches = cache._sales_local_batches(store, self.env['ab_product'].browse(moves.product_id.ids))
        batch_available = {batch['source']: batch['pieces'] for batch in batches}
        product_available, batch_requested, product_requested = (defaultdict(int) for _ in range(3))
        for batch in batches:
            product_available[batch['product']] += batch['pieces']
        for move in moves:
            qty = requested.get(move.id, 0)
            batch_requested[move.source_id.res_id] += qty
            product_requested[move.product_id.code] += qty

        allocations = self._return_allocations(receipt)
        rows = []
        for move in moves:
            code, batch = move.product_id.code, move.source_id.res_id
            returned, pending = allocations[move.id]['saved'], allocations[move.id]['pending_store']
            remaining = max(0, move.qty - returned - pending)
            available = batch_available.get(batch, 0)
            qty = requested.get(move.id, 0)
            maximum = max(0, min(remaining, available - batch_requested[batch] + qty,
                                 product_available[code] - product_requested[code] + qty))
            rows.append(dict(id=move.id, product=move.product_id.display_name, code=code, batch=batch,
                             sales_unit_id=(move.source_id.uom_sales_id or move.product_id.uom_id).id,
                             product_available=product_available[code],
                             expiry=fields.Date.to_string(move.source_id.exp_date),
                             received=move.qty, returned=returned, pending=pending, remaining=remaining,
                             available=available, maximum=maximum, affected=qty > maximum,
                             **self._return_units(move)))
        return rows

    @api.model
    def return_receipt_lines(self, store_id, receipt_id, session_token=False):
        store = self._return_store(store_id, session_token)
        receipt, moves = self._return_source(store, receipt_id)
        return dict(key=str(uuid4()), rows=self._return_rows(store, receipt, moves, {}))

    @api.model
    def receipt_picker_lines(self, store_id, receipt_id, session_token=False):
        store = self._return_store(store_id, session_token)
        receipt, moves = self._return_source(store, receipt_id)
        rows = self._return_rows(store, receipt, moves, {})
        show_cost = self.env['ab_transfer_pending_receipt']._desk_show_cost(session_token)
        sources = {move.id: move.source_id for move in moves}
        for row in rows:
            source = sources[row['id']]
            terms = source._stock_batch_revision(store)
            scale = terms.get('stock_reference_per_piece')
            if scale:
                row.update(self._transfer_recount_units(terms))
                rate, price, cost = scale / terms['unit_factor'], terms['price'], terms['unit_cost']
            else:
                rate = source.sales_reference_per_piece / source.uom_id.factor if source.uom_id.factor else 0
                price, cost = source.price, source.unit_cost
            row['price'] = price * rate
            if show_cost:
                row['cost'] = cost * rate
        return rows

    @api.model
    def confirm_receipt_return(self, store_id, receipt_id, key, lines, session_token=False):
        store = self._return_store(store_id, session_token)
        key = _key(key)
        if (not _positive(receipt_id) or not isinstance(lines, list)
                or any(not isinstance(row, dict) or set(row) != {'id', 'pieces'}
                       or not _positive(row['id']) or (not _positive(row['pieces'])
                                                     and not (type(row['pieces']) is int and row['pieces'] == 0))
                       for row in lines)):
            raise ValidationError(_('Enter valid return quantities in whole pieces.'))
        requested = {row['id']: row['pieces'] for row in lines}
        if len(requested) != len(lines) or not any(requested.values()):
            raise ValidationError(_('Enter a quantity for at least one receipt line.'))
        requested = {move_id: qty for move_id, qty in requested.items() if qty}
        selection = {str(move_id): qty for move_id, qty in requested.items()}

        try:
            store._sales_ledger_lock()
        except LockError as exc:
            # Let the request retry with a fresh snapshot before validating the quantities.
            raise ConcurrencyError(str(exc)) from exc
        existing = self._transfer_local_header(store, key)
        if existing:
            origin = (existing.transfer_outbox or {}).get('receipt_return', {})
            if origin.get('receipt_id') != receipt_id or origin.get('selection') != selection:
                raise ValidationError(_('This return reference already belongs to a different selection.'))
            return dict(key=key, name=self._transfer_doc(key).name, state='confirmed')

        receipt, moves = self._return_source(store, receipt_id)
        if requested.keys() - set(moves.ids):
            raise ValidationError(_('This receipt is not available for return.'))
        if any(move.source_id._stock_batch_revision(store).get('stock_reference_per_piece')
               for move in moves if move.id in requested):
            raise ValidationError(_(
                'This batch was recounted in another unit category. Review the supplier return through the original purchase.'))
        rows = self._return_rows(store, receipt, moves, requested)
        if any(row['affected'] for row in rows):
            return dict(state='changed', rows=rows)

        target = self._return_destination(store)
        allocations, commands = {}, []
        for move in moves:
            if move.id in requested:
                line_uuid = str(uuid4())
                allocations[line_uuid] = move.id
                commands.append(fields.Command.create(dict(line_uuid=line_uuid, source_id=move.source_id.id,
                                                           qty_sent=requested[move.id])))
        doc = self._transfer_local(self._name).create(dict(
            name='/', transfer_uuid=key, company_id=store.company_id.id, currency_id=store.company_id.currency_id.id,
            from_store_id=store.id, to_store_id=target.id, status='pending', line_ids=commands,
        ))
        doc.name = f'TR/{self._transfer_replica().db_serial}/{doc.id}'
        event = dict(self._transfer_dispatch_event(doc, store), key=key, action='dispatch', receipt_return=True,
                     token=str(uuid5(NAMESPACE_URL, f'ab-transfer:{key}:{store.code}:dispatch')))
        header = self._transfer_create_header(store, doc)
        self._transfer_local('ab_inventory').create(self._transfer_move_values(header, doc, -1, 'pending_store'))
        display = dict(self._transfer_draft_display(doc), status='pending')
        header.write(dict(transfer_queued=True, transfer_outbox=dict(
            event=event, display=display, destination=self.env['ab_sales_inventory']._offline_destination(),
            receipt_return=dict(receipt_id=receipt.id, allocations=allocations, selection=selection),
        )))
        self.env.ref('ab_sales.cron_offline_sales').sudo()._trigger()
        return dict(key=key, name=doc.name, state='confirmed')

    @api.model
    def backfill_return_purchase_numbers(self, store_id, before=0):
        if not self.env.is_system():
            raise AccessError(_('Only system administrators can manage connections.'))
        store = self._return_store(store_id, False)
        domain = (fields.Domain('store_id', '=', store.id) & fields.Domain('sales_purchase_state', '=', 'received'))
        if before:
            if not _positive(before):
                raise ValidationError(_('Invalid receipt search.'))
            domain &= fields.Domain('id', '<', before)
        headers = self.env['ab_inventory_header'].sudo().search(domain, order='id desc', limit=100)
        missing = headers.filtered(lambda header: (header.sales_purchase_payload or {}).get('key')
                                   and not header.sales_purchase_payload.get('invoice'))
        updated = 0
        if missing:
            keys = list({header.sales_purchase_payload['key'] for header in missing})
            result = self._transfer_rpc('return_purchase_numbers', store, keys=keys)
            for header in missing:
                payload = header.sales_purchase_payload
                invoice = result.get(payload['key'])
                if isinstance(invoice, str) and invoice:
                    header.sales_purchase_payload = dict(payload, invoice=invoice)
                    updated += 1
        return dict(updated=updated, unresolved=len(missing) - updated,
                    next=headers[-1].id if len(headers) == 100 else 0)


class SalesHeader(models.Model):
    _inherit = 'ab_sales_header'

    @api.model
    def _cron_offline_sales(self):
        super()._cron_offline_sales()
        transfers = self.env['ab_transfer_header']
        headers = transfers._transfer_local('ab_inventory_header').search([
            ('transfer_queued', '=', True),
        ], order='write_date, id')
        for header in headers.filtered(
                lambda row: row.transfer_outbox.get('receipt_return') or row.transfer_outbox.get('reservation')
        )[:25]:
            store = header.store_id
            try:
                with self.env.cr.savepoint():
                    transfers._transfer_deliver(header, store, header.transfer_outbox['event']['action'])
            except LockError:
                continue
            except (AccessError, UserError, ValidationError):
                # Move failed entries to the back of the bounded retry batch without changing the event.
                if store.try_lock_for_update():
                    header.invalidate_recordset(['transfer_queued', 'transfer_outbox'])
                    if header.transfer_queued:
                        header.transfer_outbox = dict(
                            header.transfer_outbox, last_attempt=fields.Datetime.to_string(fields.Datetime.now()),
                        )
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return
        stores = transfers._transfer_local('ab_inventory_header')._read_group([
            ('header_ref', '=like', RESERVATION_PREFIX + '%'), ('transfer_queued', '=', False),
        ], ['store_id'])
        for (store,) in stores:
            if not store:
                continue
            try:
                with self.env.cr.savepoint():
                    transfers._sync_reservation_releases(store)
            except (AccessError, LockError, UserError, ValidationError):
                pass
            if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(1):
                return
