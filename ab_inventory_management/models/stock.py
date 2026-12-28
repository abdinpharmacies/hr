from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .release import CORRECTION_PREFIX


RECOUNT_PREFIX = 'batch-recount/'
RECOUNT_ENGINE = object()


class CorrectionBatch(models.Model):
    _inherit = 'ab_product_source'

    inventory_correction_move_ids = fields.One2many(
        'ab_inventory', 'source_id', string='Stock Movements', bypass_search_access=True,
    )


class CorrectionStockScope(models.Model):
    _inherit = 'ab_inventory_correction_line'

    @api.model
    def _active_batch_holds(self, stores):
        return self.sudo().search([
            ('store_id', 'in', stores.ids), ('correction_id.state', '=', 'active'),
            '|', ('correction_id.correction_type', '=', 'hold'), ('closed', '=', False),
        ])


class CorrectionInventoryHeader(models.Model):
    _inherit = 'ab_inventory_header'

    def _batch_stage_movements(self):
        moves = super()._batch_stage_movements()
        held = {(line.store_id.id, line.correction_id.source_id.id)
                for line in self.env['ab_inventory_correction_line']._active_batch_holds(moves.store_id)}
        return moves.filtered(lambda move: (move.store_id.id, move.source_id.id) not in held
                              and not (move.header_ref or '').startswith((CORRECTION_PREFIX, RECOUNT_PREFIX)))


class CorrectionTransferStock(models.Model):
    _inherit = 'ab_sales_sync_request'

    def _transfer_dispatch(self, replica, sender, destination, key, event):
        lines = event.get('lines')
        if isinstance(lines, list) and all(isinstance(row, dict) and type(row.get('batch')) is int for row in lines):
            holds = self.env['ab_inventory_correction_line']._active_batch_holds(sender | destination)
            if set(holds.correction_id.source_id.ids).intersection(row['batch'] for row in lines):
                raise ValidationError(_('A batch on hold cannot be dispatched.'))
        return super()._transfer_dispatch(replica, sender, destination, key, event)

    def _standalone_pending_selection(self, header, movements, store):
        selected = super()._standalone_pending_selection(header, movements, store)
        held = self.env['ab_inventory_correction_line']._active_batch_holds(store).correction_id.source_id
        return selected.filtered(lambda move: move.source_id not in held)


class CorrectionInventoryMovement(models.Model):
    _inherit = 'ab_inventory'

    def write(self, vals):
        if vals.get('status') in ('saved', 'pending_store'):
            credits = self.filtered(lambda move: move.qty > 0 and move.status != vals['status'] and not (
                self.env.context.get('_batch_recount') is RECOUNT_ENGINE
                and (move.header_ref or '').startswith(RECOUNT_PREFIX)))
            held = {(line.store_id.id, line.correction_id.source_id.id)
                    for line in self.env['ab_inventory_correction_line']._active_batch_holds(credits.store_id)}
            if any((move.store_id.id, move.source_id.id) in held for move in credits):
                raise ValidationError(_('A batch on hold cannot be staged or received.'))
        return super().write(vals)
