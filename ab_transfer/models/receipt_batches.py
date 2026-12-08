from odoo import api, fields, models

from .workflow import _invalid


class TransferReceiptBatches(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    @api.readonly
    def transfer_receipt_sources(self, serial, origin, store, key):
        """Return batch definitions only to the pending transfer's receiver."""
        _replica, selected = self._transfer_scope(serial, origin, store, write=True)
        transfer = self._transfer_document(key, selected)
        if transfer.to_store_id.id != selected.id or transfer.status != 'pending':
            raise _invalid()
        domain = (fields.Domain('header_ref', '=', 'transfer/' + transfer.transfer_uuid)
                  & fields.Domain('model_ref', '=', 'ab_transfer_line')
                  & fields.Domain('store_id', '=', selected.id)
                  & fields.Domain('status', '=', 'pending_store')
                  & fields.Domain('qty', '>', 0))
        moves = self._transfer_engine('ab_inventory').search(domain)
        expected = {(line.id, line.batch_reference, line.qty_sent) for line in transfer.line_ids}
        if not expected or len(moves) != len(expected) or {
            (move.res_id, move.source_id.id, move.qty) for move in moves
        } != expected:
            raise _invalid()
        return dict(store=store, key=transfer.transfer_uuid, batches=self._receipt_batch_snapshot(moves.source_id))
