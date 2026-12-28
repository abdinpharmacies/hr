from odoo import api, models, _
from odoo.exceptions import ValidationError

from odoo.addons.ab_transfer.models.workflow import STANDALONE_RECEIPT_PREFIX

from .holds import _CORRECTION_RESERVATION, RECOUNT_PREFIX, _RECOUNT


class CorrectionSalesStock(models.Model):
    _inherit = 'ab_sales_inventory'

    def _sales_local_batches(self, store, products):
        rows = super()._sales_local_batches(store, products)
        if self.env.context.get('_inventory_correction_reservation') is _CORRECTION_RESERVATION:
            return rows
        held = self.env['ab_inventory_batch_hold']._blocked_batches(store)
        return [row for row in rows if (store.id, row['source']) not in held]

    def _sales_local_sellable_balances(self, store, products, *, all_products=False):
        totals = super()._sales_local_sellable_balances(store, products, all_products=all_products)
        held = self.env['ab_inventory_batch_hold']._blocked_batches(store)
        if not held or not totals:
            return totals
        scoped = self.env['ab_product'].browse(list(totals))
        for row in super()._sales_local_batches(store, scoped):
            if (store.id, row['source']) not in held:
                continue
            product = scoped.filtered(lambda item: item.code == row['product'])
            if len(product) == 1 and product.uom_id.factor > 0:
                totals[product.id] = max(0, totals[product.id] -
                                         row['pieces'] * row['reference_per_piece'] / row.get('package', {}).get('factor', product.uom_id.factor))
        return totals


class CorrectionSalesPos(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    @api.model
    def pos_refresh_pos_balances(self, store_id=None, product_ids=None, include_sync_metadata=False):
        store = self._get_store_record(store_id)
        self.env['ab_inventory_batch_hold']._refresh_holds(store)
        return super().pos_refresh_pos_balances(store_id, product_ids, include_sync_metadata)


class CorrectionStockMovement(models.Model):
    _inherit = 'ab_inventory'

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        held = self.env['ab_inventory_batch_hold']._blocked_batches(moves.store_id)
        for move in moves.sudo():
            if (self.env.context.get('_batch_recount') is _RECOUNT
                    and (move.header_ref or '').startswith(RECOUNT_PREFIX)):
                continue
            if (move.store_id.id, move.source_id.res_id) not in held:
                continue
            if ((move.qty > 0 and move.status == 'saved') or
                    (move.qty < 0 and move.model_ref == 'ab_transfer_line')):
                raise ValidationError(_('This batch is on hold. Resolve it through Inventory Management.'))
        return moves

    def write(self, vals):
        if vals.get('status') == 'saved':
            credits = self.sudo().filtered(lambda move: move.qty > 0 and move.status != 'saved')
            held = self.env['ab_inventory_batch_hold']._blocked_batches(credits.store_id)
            if any((move.store_id.id, move.source_id.res_id) in held for move in credits):
                raise ValidationError(_('This batch is on hold. Resolve it through Inventory Management.'))
        return super().write(vals)


class PendingCorrectionReceipt(models.Model):
    _inherit = 'ab_transfer_header'

    def _transfer_dispatch_event(self, doc, store):
        held = self.env['ab_inventory_batch_hold']._blocked_batches(store)
        if any((store.id, batch) in held for batch in doc.line_ids.source_id.sudo().mapped('res_id')):
            raise ValidationError(_('A batch on hold cannot be dispatched.'))
        return super()._transfer_dispatch_event(doc, store)

    def _deliver_standalone_receipt(self, header, store, expected, destination):
        result = super()._deliver_standalone_receipt(header, store, expected, destination)
        queue = header.transfer_outbox
        reference = queue.get('display', {}).get('reference') or ''
        if result['state'] == 'saved' and reference.startswith('batch-correction/'):
            header.write({'transfer_outbox': dict(queue, correction_receipt_pending=True)})
        return result

    def _acknowledge_correction_receipts(self, store, destination):
        # The receipt credit was saved by an earlier request. Never acknowledge
        # a credit that could still roll back in the current POS request.
        headers = self._transfer_local('ab_inventory_header').search([
            ('store_id', '=', store.id), ('header_ref', '=like', STANDALONE_RECEIPT_PREFIX + '%'),
            ('transfer_queued', '=', False),
        ])
        pending = headers.filtered(lambda record: (
            record.transfer_outbox.get('destination') == destination
            and record.transfer_outbox.get('correction_receipt_pending')
        ))[:100]
        if not pending:
            return
        requested = pending.mapped('res_id')
        result = self.env['ab_sales_inventory']._sales_stock_rpc(
            'inventory_management_receipts_applied', store=store.code, receipts=requested,
        )
        accepted = result.get('receipts')
        if result.get('store') != store.code or not isinstance(accepted, list) or not set(accepted) <= set(requested):
            raise ValidationError(_('Central returned an invalid receipt acknowledgement.'))
        for header in pending.filtered(lambda record: record.res_id in accepted):
            header.write({'transfer_outbox': dict(header.transfer_outbox, correction_receipt_pending=False)})
