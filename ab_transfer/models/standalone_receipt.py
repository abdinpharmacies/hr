from hashlib import sha256
import json
from uuid import NAMESPACE_URL, uuid5

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity

from .inventory import RESERVATION_PREFIX
from .workflow import _int, _invalid


ZERO_OPENING = 'zero_opening_registration'


class ZeroOpeningInventory(models.Model):
    _inherit = 'ab_inventory_header'

    def _zero_opening_document(self, store):
        if (self.model_ref != 'ab_purchase_ob_header' or not self.res_id
                or self.header_ref != f'O{self.res_id}'
                or (self.store_id and self.store_id != store)
                or (self.to_store_id and self.to_store_id != store)
                or 'ab_purchase_ob_header' not in self.env):
            return False
        document = self.env['ab_purchase_ob_header'].sudo().browse(self.res_id).exists()
        return document if document.store_id == store and document.status == 'saved' else False

    def _zero_opening_lines(self, document, moves):
        by_id = {line.id: line for line in document.line_ids}
        return moves.filtered(lambda move: (
            move.header_id == self.id and move.header_ref == self.header_ref
            and move.store_id == document.store_id and move.qty == 0 and not move.db_serial
            and move.model_ref == 'ab_purchase_ob_line' and move.res_id in by_id
            and by_id[move.res_id].source_id == move.source_id
            and by_id[move.res_id].qty == 0 and not by_id[move.res_id].bonus
            and move.source_id.product_id.code and move.source_id.uom_id.factor > 0
            and min(move.source_id.basis_box_factor, move.source_id.basis_physical_per_box,
                    move.source_id.basis_unit_factor) > 0
        ))

    def action_send_zero_opening_to_store(self):
        self.ensure_one()
        if not self.env.user.has_group('ab_purchase.group_ab_purchase_data_entry'):
            raise AccessError(_('You are not allowed to send zero-quantity opening batches.'))
        self.check_access('read')
        candidates = self.line_ids.filtered(lambda move: (
            move.model_ref == 'ab_purchase_ob_line' and move.qty == 0 and move.status == 'pending_main'
        ))
        store = candidates.store_id
        header = self.sudo()
        if not candidates and (header.json_metadata or {}).get(ZERO_OPENING):
            raise UserError(_('The zero-quantity opening batches have already been sent.'))
        if len(store) != 1:
            raise UserError(_('Select an opening balance with verified zero-quantity lines for one Branch store.'))
        store.check_access('read')
        if store.sudo().sales_company_id not in self.env.companies:
            raise AccessError(_('You are not allowed to send zero-quantity opening batches.'))
        receiver = self.env['ab_sales_sync_request']
        receiver._transfer_lock(store)
        header.lock_for_update(allow_referencing=True)
        header.invalidate_recordset()
        document = header._zero_opening_document(store)
        enrollment = receiver._standalone_pending_enrollments(store)
        if (not document or not store.active or not store.allow_sale or len(enrollment) != 1
                or not enrollment.sales_origin
                or store.sudo().sales_company_id not in enrollment.sales_api_user_id.company_ids):
            raise UserError(_('Select an opening balance with verified zero-quantity lines for one Branch store.'))
        if (header.json_metadata or {}).get(ZERO_OPENING):
            raise UserError(_('The zero-quantity opening batches have already been sent.'))
        sources = candidates.source_id.sudo().sorted('id')
        sources.lock_for_update(allow_referencing=True)
        candidates = candidates.sudo().sorted('id')
        candidates.lock_for_update(allow_referencing=True)
        sources.invalidate_recordset()
        candidates.invalidate_recordset()
        document.invalidate_recordset()
        if (candidates.filtered(lambda move: move.status != 'pending_main')
                or header._zero_opening_lines(document, candidates) != candidates
                or len(sources) != len(candidates)):
            raise UserError(_('Select an opening balance with verified zero-quantity lines for one Branch store.'))
        candidates.write({'status': 'pending_store'})
        header.write({'json_metadata': dict(header.json_metadata or {}, **{
            ZERO_OPENING: dict(store=store.id, moves=candidates.ids,
                               user=self.env.uid, sent_at=fields.Datetime.to_string(fields.Datetime.now())),
        })})
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'message': _('Zero-quantity opening batches sent for Branch confirmation.'),
            'type': 'success', 'next': {'type': 'ir.actions.client', 'tag': 'reload'},
        }}


class StandalonePendingReceipt(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _released_branch_stock_sources(self, replica, store, sources):
        released = super()._released_branch_stock_sources(replica, store, sources)
        registrations = self.env['ab_inventory'].sudo().search([
            ('store_id', '=', store.id), ('source_id', 'in', (sources - released).ids),
            ('model_ref', '=', 'ab_purchase_ob_line'), ('qty', '=', 0), ('status', '=', 'saved'),
        ])
        if not registrations:
            return released
        headers = set(registrations.mapped('header_id'))
        confirmed = set()
        events = self.env['ab_transfer_report_event'].sudo().search_fetch(
            [('replica_id', '=', replica.id)], ['event', 'result'],
        )
        for entry in events:
            event, result = entry.event or {}, entry.result or {}
            header = event.get('header_id')
            if (header in headers and event.get('action') == ZERO_OPENING and event.get('store') == store.code
                    and result.get('state') == 'saved' and result.get('registration') is True
                    and result.get('store') == store.code and result.get('header_id') == header):
                confirmed.update((header, movement_id) for movement_id in event.get('movements', ()))
        return released | registrations.filtered(lambda move: (move.header_id, move.id) in confirmed).source_id

    @api.model
    def _zero_opening_pending(self, header, moves, store):
        marker = (header.json_metadata or {}).get(ZERO_OPENING) if header else None
        if not marker or marker['store'] != store.id:
            return moves.browse()
        document = header._zero_opening_document(store)
        if not document:
            return moves.browse()
        selected = moves.filtered(lambda move: move.id in marker['moves'])
        if len(selected) != len(marker['moves']) or header._zero_opening_lines(document, selected) != selected:
            return moves.browse()
        return selected

    @api.model
    def _standalone_pending_selection(self, header, movements, store):
        prefixes = (RESERVATION_PREFIX, 'transfer/', 'transfer-return/')
        if (not header or (header.header_ref or '').startswith(prefixes)
                or (header.to_store_id and header.to_store_id != store)):
            return movements.browse()
        # The header can also own a purchase or reservation. Only claim plain
        # ledger credits, never the document's movements or an offset batch.
        offsets = movements.filtered(
            lambda move: move.qty < 0 and not (move.header_ref or '').startswith(RESERVATION_PREFIX)
        ).source_id
        eligible = movements.filtered(lambda move: (
            move.model_ref == 'ab_inventory' and not move.db_serial and move.qty > 0
            and move.header_ref and not move.header_ref.startswith(prefixes)
            and (not header.header_ref or move.header_ref == header.header_ref)
            and move.source_id and move.source_id not in offsets
        ))
        if not header.header_ref and len(set(eligible.mapped('header_ref'))) > 1:
            return movements.browse()
        return eligible

    @api.model
    def _standalone_pending_revision(self, header, moves, store, registration=False):
        if not header or not moves:
            return False
        snapshot = []
        for move in moves:
            source = move.source_id
            if (move.status != 'pending_store' or move.store_id != store or move.header_id != header.id
                    or not source.product_id.code or not source.uom_id
                    or min(source.basis_box_factor, source.basis_physical_per_box, source.basis_unit_factor) <= 0):
                return False
            try:
                pieces = stock_piece_quantity(move.qty)
            except ValueError:
                return False
            if pieces != 0 if registration else pieces <= 0:
                return False
            snapshot.append((move.id, source.id, stock_piece_payload(pieces),
                             str(move.write_date), str(source.write_date)))
        payload = (store.id, header.id, header.header_ref, str(header.write_date), snapshot)
        if registration:
            payload += (ZERO_OPENING,)
        return sha256(json.dumps(payload).encode()).hexdigest()

    @api.model
    def _standalone_pending_enrollments(self, store):
        return self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True), ('sales_api_user_id', '!=', False),
            ('allowed_sales_store_ids', 'in', store.ids),
        ], limit=2)

    @api.model
    def _standalone_pending_scope(self, serial, origin, code, header_id, revision):
        replica, stores = self._scope(serial, origin, write=True)
        store = stores.filtered(lambda record: record.code == code)
        if len(store) != 1:
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        if self._standalone_pending_enrollments(store) != replica.sudo():
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        _int(header_id)
        if (not isinstance(revision, str) or len(revision) != 64
                or any(char not in '0123456789abcdef' for char in revision)):
            raise _invalid()
        return replica, store

    @api.model
    @api.readonly
    def standalone_pending_receipt_snapshot(self, serial, origin, store, header_id, revision, registration=False):
        if type(registration) is not bool:
            raise _invalid()
        _replica, selected = self._standalone_pending_scope(serial, origin, store, header_id, revision)
        inventory = self.env['ab_inventory_header']
        moves = inventory._pending_store_movements(selected, [header_id])
        header = inventory.sudo().browse(header_id).exists()
        moves = (self._zero_opening_pending(header, moves, selected) if registration
                 else self._standalone_pending_selection(header, moves, selected))
        result = dict(state='changed', store=store, header_id=header_id, revision=revision)
        if registration:
            result['registration'] = True
        if self._standalone_pending_revision(header, moves, selected, registration) != revision:
            return result
        batches = self._receipt_batch_snapshot(moves.source_id)
        by_id = {batch['batch']: batch for batch in batches}
        display_lines = (self._zero_opening_display(moves) if registration
                         else inventory._pending_store_inventory_rows(moves)[0]['lines'])
        result.update(state='pending', reference=header.header_ref, key=str(header_id), batches=batches,
                      display_lines=display_lines, lines=[
            dict(movement=move.id, batch=move.source_id.id, pieces=stock_piece_payload(move.qty),
                 product_code=by_id[move.source_id.id]['product_code'],
                 expiry=by_id[move.source_id.id]['expiry'],
                 reference_per_piece=by_id[move.source_id.id]['reference_per_piece'])
            for move in moves
        ])
        return result

    @api.model
    def _zero_opening_display(self, moves):
        return [dict(batch_id=move.source_id.id, product_code=move.source_id.product_id.code,
                     product=move.source_id.product_id.display_name, pieces=0, quantity=0,
                     unit=move.source_id.uom_id.display_name, expiry=fields.Date.to_string(move.source_id.exp_date))
                for move in moves]

    @api.model
    def receive_standalone_pending_stock(self, serial, origin, store, header_id, revision, operator,
                                         registration=False):
        replica, selected = self._standalone_pending_scope(serial, origin, store, header_id, revision)
        if type(registration) is not bool or not isinstance(operator, str) or not operator.strip() or len(operator) > 512:
            raise _invalid()
        token = str(uuid5(NAMESPACE_URL, f'ab-standalone-pending:{replica.id}:{selected.id}:{header_id}:{revision}'))
        journal = self._transfer_engine('ab_transfer_report_event')
        domain = fields.Domain('replica_id', '=', replica.id) & fields.Domain('token', '=', token)
        result = dict(state='changed', store=store, header_id=header_id, revision=revision)
        if registration:
            result['registration'] = True
        prior = journal.search(domain, limit=1)
        if prior:
            return prior.result if bool(prior.result.get('registration')) == registration else result
        # Serialize with Central's existing pending batch staging and stock snapshot readers.
        self._transfer_lock(selected)
        prior = journal.search(domain, limit=1)
        if prior:
            return prior.result if bool(prior.result.get('registration')) == registration else result
        inventory = self.env['ab_inventory_header']
        moves = inventory._pending_store_movements(selected, [header_id])
        if not moves:
            return result
        header = inventory.sudo().browse(header_id).exists()
        if not header:
            return result
        header.lock_for_update(allow_referencing=True)
        moves.source_id.sudo().lock_for_update(allow_referencing=True)
        moves.sudo().lock_for_update(allow_referencing=True)
        header.invalidate_recordset()
        moves.source_id.invalidate_recordset()
        moves.invalidate_recordset()
        pending = inventory._pending_store_movements(selected, [header_id])
        moves = (self._zero_opening_pending(header, pending, selected) if registration
                 else self._standalone_pending_selection(header, pending, selected))
        if self._standalone_pending_revision(header, moves, selected, registration) != revision:
            return result
        moves.sudo().write({'status': 'saved'})
        result['state'] = 'saved'
        journal.create(dict(replica_id=replica.id, token=token, payload_hash=revision, result=result,
                            event=dict(action=ZERO_OPENING if registration else 'receive_standalone_pending',
                                       operator=operator.strip(),
                                       store=store, header_id=header_id, movements=moves.ids)))
        return result
