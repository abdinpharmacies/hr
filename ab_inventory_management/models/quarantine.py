from collections import defaultdict
from decimal import Decimal

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import _BRANCH_MOVEMENT_SYNC, stock_piece_quantity
from odoo.addons.ab_sales.models.receiver import _number
from odoo.addons.ab_sales.models.record_sync import _UNLINKED_STOCK


_QUARANTINE_SYNC = object()
_QUARANTINE_OFFSET = object()


def _preserve_quarantine(movements):
    if movements:
        raise AccessError(movements.env._('Quarantined return movements must be retained.'))


class InventoryQuarantineSync(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _branch_sync_handlers(self):
        return dict(super()._branch_sync_handlers(), **{'inventory.quarantine': self._sync_quarantined_returns})

    @api.model
    def _unlinked_branch_return_holds(self, replica, store, sources):
        blocked = super()._unlinked_branch_return_holds(replica, store, sources)
        if not sources:
            return blocked
        holds = self.env['ab_inventory_correction_line'].sudo()
        active = holds._active_batch_holds(store).filtered(lambda hold: hold.correction_id.source_id in sources)
        acknowledged = holds.search([
            ('store_id', '=', store.id), ('replica_id', '=', replica.id), ('acknowledged_version', '>', 0),
            ('correction_id.source_id', 'in', sources.ids),
        ])
        for hold in active | acknowledged:
            batch = hold.correction_id.source_id.id
            if hold.correction_id.correction_type != 'price':
                blocked[batch] = None
            elif batch not in blocked:
                blocked[batch] = hold.create_date
            elif blocked[batch] is not None:
                blocked[batch] = min(blocked[batch], hold.create_date)
        return blocked

    @api.model
    def _sync_quarantined_returns(self, serial, origin, store, payload, optional):
        if (optional or set(payload) != {'db_serial', 'rows'} or not isinstance(payload['rows'], list)
                or any(not isinstance(row, dict) or row.get('model_ref') != 'ab_sales_return_line'
                       for row in payload['rows'])):
            raise ValidationError(_('Invalid quarantined return delivery.'))
        receiver = self.with_context(_inventory_quarantine_sync=_QUARANTINE_SYNC)
        return receiver._sync_inventory_movements(serial, origin, store, payload, optional)


class InventoryQuarantinedReturn(models.Model):
    _inherit = 'ab_inventory'

    status = fields.Selection(
        selection_add=[('quarantined', 'Quarantined Return')],
        ondelete={'quarantined': _preserve_quarantine},
    )

    @api.model
    def _mirror_branch_movements(self, db_serial, vals_list):
        returns = [vals for vals in vals_list if vals.get('model_ref') == 'ab_sales_return_line']
        quarantine = self.env.context.get('_inventory_quarantine_sync') is _QUARANTINE_SYNC
        if returns and self.env.su:
            self._validate_quarantined_return_quantities(db_serial, returns, quarantine)
        moves = super()._mirror_branch_movements(db_serial, vals_list)
        if quarantine:
            if any(move.status != 'quarantined' for move in moves):
                raise ValidationError(_('Invalid quarantined return delivery.'))
            self._log_quarantine_movements(db_serial, moves)
        return moves

    def _log_quarantine_movements(self, db_serial, movements):
        events = self.env['ab_inventory_correction_event'].sudo()
        logged = events.search([('action', '=', 'quarantined'), ('movement_id', 'in', movements.ids)]).movement_id
        holds = self.env['ab_inventory_correction_line'].sudo().search([
            ('store_id', 'in', movements.store_id.ids),
            ('correction_id.source_id', 'in', movements.source_id.ids),
            ('replica_id.db_serial', '=', db_serial), ('acknowledged_version', '>', 0),
        ], order='id')
        by_batch = {(line.store_id.id, line.correction_id.source_id.id): line for line in holds}
        for move in movements - logged:
            line = by_batch.get((move.store_id.id, move.source_id.id))
            if not line:
                raise ValidationError(_('A quarantined return must belong to an acknowledged batch hold.'))
            line._log_stock_event('quarantined', stock_piece_quantity(move.qty), move)

    @api.model
    def _validate_quarantined_return_quantities(self, db_serial, values, quarantine):
        existing = {move.res_id: move for move in self.search([
            ('db_serial', '=', db_serial), ('res_id', 'in', [vals['res_id'] for vals in values]),
        ])}
        pending = [vals for vals in values if vals['res_id'] not in existing]
        if any((move.status == 'quarantined') != quarantine for move in existing.values()):
            raise ValidationError(_('A return stock movement was received with a different disposition.'))
        if not pending:
            return
        header_ids = {row['header_id'] for row in pending}
        headers = self.env['ab_inventory_header'].browse(header_ids).exists()
        if len(headers) != len(header_ids):
            raise ValidationError(_('Invalid quarantined return delivery.'))
        receipt_headers = headers.filtered(lambda header: header.model_ref == 'ab_sales_sync_request')
        if receipt_headers:
            receipt_header_ids = set(receipt_headers.ids)
            self._validate_historical_return_stock(db_serial, receipt_headers, [
                row for row in pending if row['header_id'] in receipt_header_ids
            ], quarantine)
            pending = [row for row in pending if row['header_id'] not in receipt_header_ids]
            headers -= receipt_headers
            if not pending:
                return
        unlinked = headers.filtered(lambda header: not header.model_ref and not header.res_id)
        if unlinked:
            if quarantine or self.env.context.get('_unlinked_branch_stock') is not _UNLINKED_STOCK:
                raise ValidationError(_('Invalid quarantined return delivery.'))
            unlinked_ids = set(unlinked.ids)
            pending = [row for row in pending if row['header_id'] not in unlinked_ids]
            headers -= unlinked
            if not pending:
                return
        if any(header.model_ref != 'ab_sales_return_line' for header in headers):
            raise ValidationError(_('Invalid quarantined return delivery.'))

        source_ids = {row['source_id'] for row in pending}
        store_ids = {row['store_id'] for row in pending}
        returns = self.env['ab_sales_return_line'].browse(headers.mapped('res_id'))
        line_by_header = {header.id: returns.browse(header.res_id) for header in headers}
        sold = returns.sale_line_id
        holds = self.env['ab_inventory_correction_line'].sudo().search([
            ('store_id', 'in', list(store_ids)), ('correction_id.source_id', 'in', list(source_ids)),
            ('replica_id.db_serial', '=', db_serial), ('acknowledged_version', '>', 0),
        ])
        held = {(item.store_id.id, item.correction_id.source_id.id): item for item in holds}
        if not quarantine and not held:
            return
        first_ack = {}
        if not quarantine:
            events = self.env['ab_inventory_correction_event'].sudo().search([
                ('line_id', 'in', holds.ids), ('action', '=', 'acknowledged'),
            ], order='id')
            for event in events:
                first_ack.setdefault(event.line_id.id, event.create_date)
        sold_quantities = defaultdict(Decimal)
        for store_id, sale_line, source, qty, _rate in self._return_evidence_movements(
                'ab_sales_line', sold.ids, store_ids, ['saved']):
            sold_quantities[store_id, sale_line, source.id] -= Decimal(str(qty))
        all_returns = self.env['ab_sales_return_line'].search([('sale_line_id', 'in', sold.ids)])
        sold_by_return = {line.id: line.sale_line_id.id for line in all_returns}
        returned = defaultdict(Decimal)
        by_line = defaultdict(Decimal)
        for store_id, line_id, source, qty, rate in self._return_evidence_movements(
                'ab_sales_return_line', all_returns.ids, store_ids, ['saved', 'quarantined']):
            returned[store_id, sold_by_return[line_id], source.id] += Decimal(str(qty))
            by_line[line_id] += Decimal(str(qty)) * rate
        sources = {source.id: source for source in self.env['ab_product_source'].browse(source_ids)}
        for row in pending:
            store_id, source_id = row['store_id'], row['source_id']
            line = line_by_header[row['header_id']]
            source = sources[source_id]
            qty = stock_piece_quantity(row['qty'])
            header = headers.browse(row['header_id'])
            version = (header.json_metadata or {}).get('_batch_revisions', {}).get(str(row['res_id']), 1)
            rate = self._return_batch_rate(source, header.store_id, version)
            hold = held.get((store_id, source_id))
            if quarantine and not hold:
                raise ValidationError(_('A quarantined return must belong to an acknowledged batch hold.'))
            if (not quarantine and hold and hold.correction_id.state == 'active'
                    and (hold.correction_id.correction_type != 'recount' or not hold.closed)):
                acknowledged = first_ack.get(hold.id)
                if acknowledged and line.header_id.occurred_at >= acknowledged.replace(microsecond=0):
                    raise ValidationError(_('Return stock for a held batch must be delivered to quarantine.'))
            if not quarantine and not hold:
                # Preserve the established return workflow for batches outside correction scope.
                by_line[line.id] += qty * rate
                continue
            key = (store_id, line.sale_line_id.id, source_id)
            returned[key] += qty
            by_line[line.id] += qty * rate
            if returned[key] > sold_quantities.get(key, Decimal(0)):
                raise ValidationError(_('The return exceeds the available quantity from the original batch.'))
        if any(by_line[line.id] > _number(line.qty) * _number(line.factor, True) + Decimal('0.000001')
               for line in returns):
            raise ValidationError(_('The return exceeds the available quantity from the original batch.'))

    @api.model
    def _validate_historical_return_stock(self, db_serial, headers, movements, quarantine):
        if quarantine:
            raise ValidationError(_('Invalid quarantined return delivery.'))

        # Historical headers point to accepted sync receipts, not native return lines.
        receipts = self.env['ab_sales_sync_request'].browse(headers.mapped('res_id')).exists()
        receipts_by_id = {receipt.id: receipt for receipt in receipts}
        authorized = {}
        for header in headers:
            receipt = receipts_by_id.get(header.res_id)
            if not receipt or receipt.replica_id.db_serial != db_serial:
                raise ValidationError(_('Invalid quarantined return delivery.'))
            snapshot, result = receipt.snapshot or {}, receipt.result or {}
            return_id = result.get('res_id')
            if (snapshot.get('schema') != 'branch-historical-return-1' or result.get('state') != 'received'
                    or receipt.source_reference != f'{header.store_id.code}:return:{return_id}'
                    or header.header_ref != f'branch-return/historical/{db_serial}/{return_id}'):
                raise ValidationError(_('Invalid quarantined return delivery.'))
            for row in snapshot['rows']:
                key = (header.id, header.store_id.id, row['res_id'], row['source'])
                authorized[key] = stock_piece_quantity(row['qty'])

        held_batches = {
            (hold.store_id.id, hold.correction_id.source_id.id)
            for hold in self.env['ab_inventory_correction_line']._active_batch_holds(headers.store_id)
        }
        for row in movements:
            key = (row['header_id'], row['store_id'], row['res_id'], row['source_id'])
            if authorized.get(key) != stock_piece_quantity(row['qty']):
                raise ValidationError(_('Invalid quarantined return delivery.'))
            if (row['store_id'], row['source_id']) in held_batches:
                raise ValidationError(_('Return stock for a held batch must be delivered to quarantine.'))

    def _return_evidence_movements(self, model_name, line_ids, store_ids, states):
        # Native mirrors keep the Branch movement ID on the movement and
        # link the Central sale/return line through its inventory header.
        headers = self.env['ab_inventory_header'].search([
            ('store_id', 'in', list(store_ids)), ('model_ref', '=', model_name), ('res_id', 'in', line_ids),
        ])
        linked = {header.id: header for header in headers}
        domain = [
            ('store_id', 'in', list(store_ids)), ('model_ref', '=', model_name), ('status', 'in', states),
            '|', '&', ('db_serial', '>', 0), ('header_id', 'in', headers.ids),
            '&', ('db_serial', 'in', [False, 0]), ('res_id', 'in', line_ids),
        ]
        rows = []
        for move in self.search(domain):
            header = linked.get(move.header_id) if move.db_serial else None
            version = (header.json_metadata or {}).get('_batch_revisions', {}).get(str(move.res_id), 1) if header else 1
            rate = self._return_batch_rate(move.source_id, move.store_id, version)
            rows.append((move.store_id.id, header.res_id if header else move.res_id, move.source_id, move.qty, rate))
        return rows

    def _return_batch_rate(self, source, store, version):
        if version == 1:
            return _number(source.basis_box_factor, True) / _number(source.basis_physical_per_box, True)
        return _number(source._stock_batch_revision(store, version)['reference_per_piece'], True)

    def _create_one_ab_inventory_abdininventory(self, vals):
        if (self.env.context.get('_inventory_quarantine_sync') is _QUARANTINE_SYNC
                and self.env.context.get('_branch_movement_sync') is _BRANCH_MOVEMENT_SYNC
                and self.env.su):
            vals = dict(vals, status='quarantined')
        return super()._create_one_ab_inventory_abdininventory(vals)

    @api.model_create_multi
    def create(self, vals_list):
        approved = self.env.su and self.env.context.get('_inventory_quarantine_offset') is _QUARANTINE_OFFSET
        offsets = [vals for vals in vals_list if vals.get('status') == 'quarantined']
        if offsets and (not approved or any(vals.get('qty', 0) >= 0 for vals in offsets)):
            raise AccessError(_('Create quarantine stock through the customer return workflow.'))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('status') == 'quarantined':
            raise AccessError(_('Create quarantine stock through the customer return workflow.'))
        return super().write(vals)
