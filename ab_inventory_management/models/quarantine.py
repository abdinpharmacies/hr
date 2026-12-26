from decimal import Decimal

import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload
from odoo.addons.ab_sales.models.record_sync import _record_retryable
from odoo.addons.ab_sales.models.stock_ledger import InventoryMove, _RECORD_MOVEMENT


_QUARANTINE_OFFSET = object()


def _preserve_quarantine(movements):
    if movements:
        raise AccessError(movements.env._('Quarantined return movements must be retained.'))


class InventoryQuarantinedReturn(models.Model):
    _inherit = 'ab_inventory'

    status = fields.Selection(
        selection_add=[('quarantined', 'Quarantined Return')],
        ondelete={'quarantined': _preserve_quarantine},
    )

    @api.model_create_multi
    def create(self, vals_list):
        approved = self.env.su and self.env.context.get('_inventory_quarantine_offset') is _QUARANTINE_OFFSET
        offsets = [vals for vals in vals_list if vals.get('status') == 'quarantined']
        if offsets and (not approved or any(vals.get('qty', 0) >= 0 for vals in offsets)):
            raise AccessError(_('Create quarantine stock through the customer return workflow.'))
        returns = [vals for vals in vals_list if vals.get('model_ref') == 'ab_sales_return_line'
                   and vals.get('status') == 'saved' and (vals.get('qty') or 0) > 0]
        if (returns and self.env.su and self.env.context.get('_record_movement') is _RECORD_MOVEMENT):
            from .recount import _RECOUNT

            stores = self.env['ab_store'].browse({vals['store_id'] for vals in returns})
            held = self.env['ab_inventory_batch_hold']._blocked_batches(stores)
            sources = self.env['ab_product_source'].browse({vals['source_id'] for vals in returns})
            batch_by_source = {source.id: source.res_id for source in sources}
            marker, incompatible = self.env.context.get('_recount_return_quarantine', (None, ()))
            quarantine = {id(vals) for vals in returns if (vals['store_id'], batch_by_source[vals['source_id']]) in held
                          or marker is _RECOUNT and (vals['res_id'], vals['source_id']) in incompatible}
            vals_list = [dict(vals, status='quarantined') if id(vals) in quarantine else vals for vals in vals_list]
        return super().create(vals_list)

    def _posted_sales_movements(self):
        return super()._posted_sales_movements() | self.filtered(lambda move: move.status == 'quarantined')

    def write(self, vals):
        if vals.get('status') == 'quarantined':
            raise AccessError(_('Create quarantine stock through the customer return workflow.'))
        return super().write(vals)

    def _set_quarantine_sync_state(self, state):
        if (not self.env.su or state not in ('queued', 'received', 'attention')
                or any(move.status != 'quarantined' or move.sync_state not in ('queued', 'attention') for move in self)):
            raise AccessError(_('Quarantined return movements must be retained.'))
        return super(InventoryMove, self).write({'sync_state': state})


class InventoryReturnEvidence(models.Model):
    _inherit = 'ab_sales_return_header'

    @api.model
    def _sales_return_batch_evidence(self, original):
        issued, previous = super()._sales_return_batch_evidence(original)
        prior_lines = {line.id: line.sale_line_id for line in previous.line_ids}
        for line_id, source, qty in self.env['ab_inventory'].sudo()._read_group([
            ('store_id', '=', original.store_id.id), ('status', '=', 'quarantined'),
            ('model_ref', '=', 'ab_sales_return_line'), ('res_id', 'in', list(prior_lines)),
        ], ['res_id', 'source_id'], ['qty:sum']):
            key = (prior_lines[line_id], source.id)
            issued[key] = issued.get(key, Decimal(0)) - Decimal(str(qty))
        return issued, previous


class QuarantineDelivery(models.Model):
    _inherit = 'ab_store'

    def _deliver_record_inventory(self, limit=100, *, manual=False):
        result = super()._deliver_record_inventory(limit, manual=manual)
        self._deliver_quarantined_returns(limit=limit, manual=manual)
        return result

    def _deliver_quarantined_returns(self, limit=100, *, manual=False):
        self.ensure_one()
        moves = self.env['ab_inventory'].sudo().search([
            ('store_id', '=', self.id), ('status', '=', 'quarantined'),
            ('model_ref', '=', 'ab_sales_return_line'), ('sync_state', 'in', ['queued', 'attention'] if manual else ['queued']),
        ], order='id', limit=limit)
        if not moves:
            return
        moves.lock_for_update(allow_referencing=True)
        moves.invalidate_recordset(['sync_state'])
        moves = moves.filtered(lambda move: move.sync_state in ('queued', 'attention'))
        if not moves:
            return
        try:
            replica = self._record_sync_replica()
            return_lines = self.env['ab_sales_return_line'].sudo().browse(moves.mapped('res_id')).exists()
            by_id = {line.id: line for line in return_lines}
            if any(move.res_id not in by_id or not by_id[move.res_id].header_id.posted_at
                   or by_id[move.res_id].header_id.store_id != self or not move.source_id.res_id for move in moves):
                raise ValidationError(_('Invalid quarantined return delivery.'))
            rows = [dict(res_id=move.id, line=move.res_id, source=move.source_id.res_id,
                         model_ref=move.model_ref, qty=stock_piece_payload(move.qty)) for move in moves]
            for move, row in zip(moves, rows):
                version = move._sales_batch_revision()
                if version != 1:
                    row['batch_revision'] = version
            result = self.env['ab_sales_inventory']._branch_sync_rpc(
                'inventory.quarantine', self.code, dict(db_serial=replica.db_serial, rows=rows),
            )
            if result == dict(state='waiting_document', db_serial=replica.db_serial, res_ids=[]):
                moves._set_quarantine_sync_state('queued')
                return
            if result != dict(state='received', db_serial=replica.db_serial, res_ids=sorted(moves.ids)):
                raise ValidationError(_('Invalid quarantined return delivery.'))
        except (requests.RequestException, UserError) as error:
            moves._set_quarantine_sync_state('queued' if _record_retryable(error) else 'attention')
            return
        moves._set_quarantine_sync_state('received')


class QuarantineDeliveryStatus(models.AbstractModel):
    _inherit = 'ab_sales_outbox_mixin'

    @api.model
    def _record_sync_counts(self, stores):
        counts = super()._record_sync_counts(stores)
        for state, total in self.env['ab_inventory'].sudo()._read_group([
            ('store_id', 'in', stores.ids), ('status', '=', 'quarantined'),
            ('sync_state', 'in', list(counts)),
        ], ['sync_state'], ['__count']):
            counts[state] += total
        return counts
