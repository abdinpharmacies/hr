from collections import defaultdict
from hashlib import sha256
import json

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .inventory import RESERVATION_PREFIX
from .workflow import _int, _invalid, _uuid


class ReservationReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def stock_reservation_capability(self, serial, origin, store):
        self._transfer_scope(serial, origin, store, write=True)
        return {'version': 1}

    @api.model
    def post_stock_reservation(self, serial, origin, store, event):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if not isinstance(event, dict) or event.get('action') not in ('reserve', 'cancel_reservation'):
            raise _invalid()
        action = event['action']
        keys = {'action', 'key', 'token'} | ({'lines', 'description'} if action == 'reserve' else set())
        if set(event) != keys:
            raise _invalid()
        key, token = _uuid(event['key']), _uuid(event['token'])
        if action == 'reserve':
            self._validate_reservation_payload(event)

        digest = sha256(json.dumps([store, event], sort_keys=True, allow_nan=False).encode()).hexdigest()
        journal = self._transfer_engine('ab_transfer_report_event')
        domain = [('replica_id', '=', replica.id), ('token', '=', token)]
        prior = journal.search(domain, limit=1)
        if prior:
            if prior.payload_hash != digest:
                raise _invalid()
            return prior.result

        # A store row lock also serializes transfers and sales posting. Allow
        # purchase notices to reference the store while locking their batches.
        selected = selected.sudo()
        selected.lock_for_update(allow_referencing=True)
        selected.sales_stock_revision += 1
        prior = journal.search(domain, limit=1)
        if prior:
            if prior.payload_hash != digest:
                raise _invalid()
            return prior.result

        ref = f'{RESERVATION_PREFIX}{replica.id}/{selected.id}/{key}'
        headers = self._transfer_engine('ab_inventory_header')
        header = headers.search([('store_id', '=', selected.id), ('header_ref', '=', ref)], limit=1)
        moves = self._transfer_engine('ab_inventory').search([
            ('store_id', '=', selected.id), ('header_ref', '=', ref),
        ])
        if action == 'reserve':
            if header or moves:
                raise _invalid()
            state = self._reserve_same_store(selected, ref, event['lines'])
        else:
            if not moves:
                raise AccessError(_('This reservation is not available to this store.'))
            state = self._cancel_same_store_reservation(selected, moves)
        result = dict(state=state, key=key, token=token, store=store, reference=ref)
        entry = journal.create(dict(replica_id=replica.id, token=token, payload_hash=digest,
                                    result=result, event=event))
        if state == 'reserved' and action == 'reserve':
            headers.search([('store_id', '=', selected.id), ('header_ref', '=', ref)], limit=1).write({
                'res_id': entry.id,
            })
        return result

    @api.model
    def _validate_reservation_payload(self, event):
        lines, notes = event['lines'], event['description']
        if not isinstance(notes, str) or len(notes) > 4000 or not isinstance(lines, list) or not 0 < len(lines) <= 100:
            raise _invalid()
        seen = set()
        for row in lines:
            if not isinstance(row, dict) or set(row) != {'batch', 'pieces', 'receipt_kind', 'receipt'}:
                raise _invalid()
            batch = _int(row['batch'])
            _int(row['pieces'])
            if batch in seen:
                raise _invalid()
            seen.add(batch)
            if row['receipt_kind'] == 'purchase':
                _int(row['receipt'])
            elif row['receipt_kind'] == 'issue':
                _uuid(row['receipt'])
            elif row['receipt_kind'] is not False or row['receipt'] is not False:
                raise _invalid()

    @api.model
    def _reserve_same_store(self, store, ref, lines):
        sources = self.env['ab_product_source'].browse([line['batch'] for line in lines]).exists()
        sources.check_access('read')
        if len(sources) != len(lines):
            return 'refused'
        inventory = self.env['ab_inventory']
        document_lines = ('ab_purchase_line', 'ab_purchase_ob_line')
        positive = inventory.search([
            ('store_id', '=', store.id), ('status', '=', 'saved'), ('qty', '>', 0),
            ('source_id', 'in', sources.ids), ('model_ref', 'in', document_lines + ('ab_transfer_line',)),
        ], order='id').grouped('source_id')
        prior = inventory.search([
            ('store_id', '=', store.id), ('status', '=', 'pending_main'), ('qty', '>', 0),
            ('source_id', 'in', sources.ids), ('header_ref', '=like', RESERVATION_PREFIX + '%'),
        ], order='id').grouped('source_id')
        headers = self._transfer_engine('ab_inventory_header')
        ids = {move.header_id for groups in (positive, prior) for group in groups.values() for move in group}
        by_header = {header.id: header for header in headers.browse(list(ids)).exists()
                     if not header.store_id or header.store_id == store}
        header_ids = {}
        balances = {source.id: qty for _, source, qty in self._balances(store, sources.product_id.mapped('code'))}
        today = fields.Date.context_today(self)
        issue_docs = {}
        purchase_ids = [row['receipt'] for row in lines if row['receipt_kind'] == 'purchase']
        purchase_lines = self.env['ab_purchase_line'].sudo().search([
            ('header_id', 'in', purchase_ids), ('header_id.store_id', '=', store.id),
            ('source_id', 'in', sources.ids),
        ])
        invoices_by_line = {line.id: line.header_id.id for line in purchase_lines}
        sources_by_id = {source.id: source for source in sources}
        for row in lines:
            source = sources_by_id[row['batch']]
            received = positive.get(source, inventory)
            moves = received
            if row['receipt_kind'] == 'purchase':
                moves = moves.filtered(lambda move: move.model_ref == 'ab_purchase_line'
                                       and invoices_by_line.get(move.res_id) == row['receipt'])
            elif row['receipt_kind'] == 'issue':
                key = row['receipt']
                if key not in issue_docs:
                    docs = self._transfer_engine('ab_transfer_header').search([
                        ('transfer_uuid', '=', key), ('to_store_id', '=', store.id), ('status', '=', 'saved'),
                    ], limit=1)
                    issue_docs[key] = set(docs.line_ids.ids)
                moves = moves.filtered(lambda move: move.model_ref == 'ab_transfer_line'
                                       and move.res_id in issue_docs[key])
            if (row['pieces'] > min(balances.get(source.id, 0), sum(moves.mapped('qty')))
                    or (source.exp_date and source.exp_date < today)):
                return 'refused'
            # Prefer the original purchase/opening balance for this store.
            # Where that does not exist, reuse the batch's existing same-store
            # reservation or receipt header before creating a new one.
            candidates = moves.filtered(lambda move: move.model_ref in document_lines)
            if not candidates:
                candidates = received.filtered(lambda move: move.model_ref in document_lines)
            candidates |= prior.get(source, inventory) | moves
            header_ids[source.id] = next((item.header_id for item in candidates if item.header_id in by_header), False)

        fallback = headers.browse()
        if not all(header_ids.values()):
            fallback = headers.create(dict(header_ref=ref, store_id=store.id, to_store_id=store.id,
                                           model_ref='ab_transfer_report_event'))
        self._transfer_engine('ab_inventory').create([
            dict(header_id=header_ids[row['batch']] or fallback.id, header_ref=ref,
                 res_id=header_ids[row['batch']] or fallback.id, store_id=store.id,
                 source_id=row['batch'], status=status, qty=sign * row['pieces'])
            for row in lines for sign, status in ((-1, 'saved'), (1, 'pending_main'))
        ])
        return 'reserved'

    @api.model
    def _cancel_same_store_reservation(self, store, moves):
        if all(move.status == 'cancelled' for move in moves):
            return 'cancelled'
        credits = moves.filtered(lambda move: move.status == 'pending_main' and move.qty > 0)
        debits = moves.filtered(lambda move: move.status == 'saved' and move.qty < 0)
        if not credits or len(credits) + len(debits) != len(moves):
            return 'used'
        if {(m.source_id.id, m.qty) for m in credits} != {(m.source_id.id, -m.qty) for m in debits}:
            raise _invalid()
        self.env['ab_purchase_notice_header']._lock_submission_rows(credits.source_id)
        pending = self.env['ab_inventory']._pending_batch_credits(store, credits.source_id)
        remaining = {move.id: qty for pairs in pending.values() for move, qty in pairs}
        if any(remaining.get(move.id) != move.qty for move in credits):
            return 'used'
        moves.write({'status': 'cancelled'})
        return 'cancelled'

    @api.model
    def stock_reservation_release_totals(self, serial, origin, store, keys):
        replica, selected = self._transfer_scope(serial, origin, store)
        if not isinstance(keys, list) or len(keys) > 100:
            raise _invalid()
        refs = {f'{RESERVATION_PREFIX}{replica.id}/{selected.id}/{_uuid(key)}': key for key in keys}
        rows = self.env['ab_inventory']._read_group([
            ('store_id', '=', selected.id), ('header_ref', 'in', list(refs)),
            ('status', '=', 'saved'), ('qty', '>', 0),
        ], ['header_ref', 'source_id'], ['qty:sum'])
        totals = defaultdict(dict)
        for ref, batch, qty in rows:
            totals[refs[ref]][str(batch.id)] = qty
        return {'totals': dict(totals)}


class PurchaseNoticeLine(models.Model):
    _inherit = 'ab_purchase_notice_line'

    @api.depends('source_id', 'header_id.purchase_header_id.store_id')
    def _compute_last_inventory_id(self):
        super()._compute_last_inventory_id()
        # An invoice-linked notice must use its own store even when the same
        # batch was also received at another branch.
        for line in self.filtered(lambda record: record.purchase_header_id and record.source_id):
            store = line.purchase_header_id.store_id
            if not self.env['ab_purchase_header']._uses_store_ledger(store):
                line.last_inventory_id = self.env['ab_inventory'].search([
                    ('store_id', '=', store.id), ('source_id', '=', line.source_id.id),
                    ('status', '=', 'pending_main'),
                ], limit=1, order='id desc')

    @api.depends('last_inventory_id')
    def _compute_invoice_available_qty(self):
        super()._compute_invoice_available_qty()
        lines = self.filtered(lambda line: line.last_inventory_id and line.source_id
                              and line.source_id._has_purchase_stock_basis())
        stores = lines.last_inventory_id.store_id
        rows = self.env['ab_inventory']._read_group([
            ('source_id', 'in', lines.source_id.ids), ('store_id', 'in', stores.ids),
            ('status', 'in', ('saved', 'pending_main', 'pending_store')),
        ], ['store_id', 'source_id', 'status'], ['qty:sum'])
        totals, pending = {}, {}
        for store, source, status, qty in rows:
            key = (store.id, source.id)
            totals[key] = totals.get(key, 0) + qty
            if status == 'pending_main':
                pending[key] = qty
        for line in lines:
            store = line.last_inventory_id.store_id
            if self.env['ab_purchase_header']._uses_store_ledger(store):
                continue
            key = (store.id, line.source_id.id)
            physical = max(0, min(pending.get(key, 0), totals.get(key, 0)))
            line.available_qty = max(0, line.source_id._from_physical(physical) - line.available_bonus)


class PurchaseNoticeHeader(models.Model):
    _inherit = 'ab_purchase_notice_header'

    def _validate_notice(self):
        super()._validate_notice()
        if self.purchase_header_id:
            return
        moves = self.env['ab_inventory'].sudo().search([
            ('source_id', 'in', self.line_ids.source_id.ids),
            ('status', '=', 'pending_main'), ('header_ref', '=like', RESERVATION_PREFIX + '%'),
        ]).grouped('source_id')
        for line in self.line_ids:
            reservations = moves.get(line.source_id.sudo())
            if not reservations:
                continue
            if (len(reservations.store_id) != 1 or line.last_inventory_id.store_id != reservations.store_id
                    or line.source_id.sudo().purchase_line_ids.header_id.supplier_id != self.supplier_id.sudo()):
                raise ValidationError(_('Select the original invoice or review the reservation store and supplier.'))
