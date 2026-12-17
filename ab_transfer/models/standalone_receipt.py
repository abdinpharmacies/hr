from hashlib import sha256
import json
from uuid import NAMESPACE_URL, uuid5

from odoo import api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity

from .inventory import RESERVATION_PREFIX
from .workflow import _int, _invalid


class StandalonePendingReceipt(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _standalone_pending_moves(self, store, header_ids):
        return self.env['ab_inventory'].search(
            fields.Domain('store_id', '=', store.id)
            & fields.Domain('header_id', 'in', header_ids)
            & fields.Domain('status', '=', 'pending_store'), order='id',
        )

    @api.model
    def _standalone_pending_revision(self, header, moves, store):
        if (not header or not moves or not header.header_ref
                or header.model_ref not in (False, 'ab_inventory')
                or header.header_ref.startswith((RESERVATION_PREFIX, 'transfer/', 'transfer-return/'))
                or (header.to_store_id and header.to_store_id != store)):
            return False
        snapshot = []
        for move in moves:
            source = move.source_id
            if (move.status != 'pending_store' or move.store_id != store
                    or move.header_id != header.id or move.header_ref != header.header_ref
                    or move.model_ref != 'ab_inventory' or move.db_serial or not source
                    or not source.product_id.code or not source.uom_id
                    or min(source.basis_box_factor, source.basis_physical_per_box, source.basis_unit_factor) <= 0):
                return False
            try:
                pieces = stock_piece_quantity(move.qty)
            except ValueError:
                return False
            if pieces <= 0:
                return False
            snapshot.append((move.id, source.id, stock_piece_payload(pieces),
                             str(move.write_date), str(source.write_date)))
        payload = (store.id, header.id, header.header_ref, str(header.write_date), snapshot)
        return sha256(json.dumps(payload).encode()).hexdigest()

    @api.model
    def _standalone_pending_scope(self, serial, origin, code, header_id, revision):
        replica, stores = self._scope(serial, origin, write=True)
        store = stores.filtered(lambda record: record.code == code)
        if len(store) != 1:
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        enrolled = self.env['ab_replica_db'].sudo().search([
            ('active', '=', True), ('receive_branch_sales', '=', True), ('sales_api_user_id', '!=', False),
            ('allowed_sales_store_ids', 'in', store.ids),
        ], limit=2)
        if enrolled != replica.sudo():
            raise AccessError(self.env._('Branch sales stock access is unavailable.'))
        _int(header_id)
        if (not isinstance(revision, str) or len(revision) != 64
                or any(char not in '0123456789abcdef' for char in revision)):
            raise _invalid()
        return replica, store

    @api.model
    @api.readonly
    def standalone_pending_receipt_snapshot(self, serial, origin, store, header_id, revision):
        _replica, selected = self._standalone_pending_scope(serial, origin, store, header_id, revision)
        moves = self._standalone_pending_moves(selected, [header_id])
        header = self.env['ab_inventory_header'].sudo().browse(header_id).exists() if moves else False
        result = dict(state='changed', store=store, header_id=header_id, revision=revision)
        if self._standalone_pending_revision(header, moves, selected) != revision:
            return result
        batches = self._receipt_batch_snapshot(moves.source_id)
        by_id = {batch['batch']: batch for batch in batches}
        result.update(state='pending', reference=header.header_ref, key=str(header_id), batches=batches, lines=[
            dict(movement=move.id, batch=move.source_id.id, pieces=stock_piece_payload(move.qty),
                 product_code=by_id[move.source_id.id]['product_code'],
                 expiry=by_id[move.source_id.id]['expiry'],
                 reference_per_piece=by_id[move.source_id.id]['reference_per_piece'])
            for move in moves
        ])
        return result

    @api.model
    def receive_standalone_pending_stock(self, serial, origin, store, header_id, revision, operator):
        replica, selected = self._standalone_pending_scope(serial, origin, store, header_id, revision)
        if not isinstance(operator, str) or not operator.strip() or len(operator) > 512:
            raise _invalid()
        token = str(uuid5(NAMESPACE_URL, f'ab-standalone-pending:{replica.id}:{selected.id}:{header_id}:{revision}'))
        journal = self._transfer_engine('ab_transfer_report_event')
        domain = fields.Domain('replica_id', '=', replica.id) & fields.Domain('token', '=', token)
        result = dict(state='changed', store=store, header_id=header_id, revision=revision)
        prior = journal.search(domain, limit=1)
        if prior:
            return prior.result
        # Serialize with Central's existing pending batch staging and stock snapshot readers.
        self._transfer_lock(selected)
        prior = journal.search(domain, limit=1)
        if prior:
            return prior.result
        moves = self._standalone_pending_moves(selected, [header_id])
        if not moves:
            return result
        header = self.env['ab_inventory_header'].sudo().browse(header_id).exists()
        if not header:
            return result
        header.lock_for_update(allow_referencing=True)
        moves.source_id.sudo().lock_for_update(allow_referencing=True)
        moves.sudo().lock_for_update(allow_referencing=True)
        header.invalidate_recordset()
        moves.source_id.invalidate_recordset()
        moves.invalidate_recordset()
        moves = self._standalone_pending_moves(selected, [header_id])
        if self._standalone_pending_revision(header, moves, selected) != revision:
            return result
        moves.sudo().write({'status': 'saved'})
        result['state'] = 'saved'
        journal.create(dict(replica_id=replica.id, token=token, payload_hash=revision, result=result,
                            event=dict(action='receive_standalone_pending', operator=operator.strip(),
                                       store=store, header_id=header_id, movements=moves.ids)))
        return result
