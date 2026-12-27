from math import isfinite
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity


CORRECTION_PREFIX = 'batch-correction/'


class InventoryCorrectionRelease(models.Model):
    _inherit = 'ab_inventory_correction_line'

    product_id = fields.Many2one(related='correction_id.source_id.product_id')
    eligible_uom_ids = fields.Many2many(related='product_id.uom_ids', string='Eligible Units')
    corrected_uom_id = fields.Many2one('ab_product_uom', string='Corrected Unit')
    corrected_price = fields.Float(string='Selling Price', digits=(16, 3))
    corrected_purchase_price = fields.Float(string='Purchase Price', digits=(16, 3))
    corrected_reference = fields.Char(readonly=True, copy=False)
    release_pieces = fields.Float(string='Quantity to Release', digits=(16, 6))
    closed = fields.Boolean(readonly=True, copy=False)
    has_quarantined_returns = fields.Boolean(compute='_compute_has_quarantined_returns')
    reservation_converted = fields.Boolean(compute='_compute_has_quarantined_returns')

    @api.depends('event_ids.action')
    def _compute_has_quarantined_returns(self):
        for line in self:
            actions = line.event_ids.mapped('action')
            line.has_quarantined_returns = 'quarantined' in actions
            line.reservation_converted = 'converted' in actions

    def write(self, vals):
        editable = {'corrected_uom_id', 'corrected_price', 'corrected_purchase_price', 'release_pieces'}
        if not vals or set(vals) - editable:
            return super().write(vals)
        self._lock_correction_stock()
        if any(
            ('release_pieces' in vals and (not line.reservation_converted or line.closed))
            or (set(vals) - {'release_pieces'} and (
                line.corrected_source_id or (line.decision != 'reserved' and not line.has_quarantined_returns)
            ))
            for line in self
        ):
            raise AccessError(_('Only an open reservation or quarantined return can be corrected or released.'))
        return self._set_workflow(vals)

    def action_open_correction_store(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window', 'name': _('Store Details'), 'res_model': self._name,
            'res_id': self.id, 'views': [(self.env.ref('ab_inventory_management.correction_store_form').id, 'form')],
            'target': 'current',
        }

    def _lock_correction_stock(self):
        self.check_access('read')
        self.correction_id._check_manager_scope()
        if self.filtered('submission_status'):
            raise UserError(_('Use Correction Requests to apply the submitted correction.'))
        self.env['ab_sales_sync_request']._transfer_lock(self.store_id)
        self.invalidate_recordset()
        self.correction_id.invalidate_recordset()
        if any(line.correction_id.state != 'active' for line in self):
            raise UserError(_('The batch hold must be active.'))

    def _correction_ref(self):
        self.ensure_one()
        return CORRECTION_PREFIX + self.hold_key

    def _corrected_pending_balance(self):
        self.ensure_one()
        return stock_piece_quantity(round(sum(self.env['ab_inventory'].sudo().search([
            ('store_id', '=', self.store_id.id),
            ('source_id', '=', self.corrected_source_id.id),
            ('header_ref', '=', self._correction_ref()),
            ('status', '=', 'pending_main'),
        ]).mapped('qty')), 6))

    def action_request_reservation_cancellation(self):
        self.ensure_one()
        self._lock_correction_stock()
        if self.decision != 'reserved' or self.reservation_converted or self.closed:
            raise UserError(_('Only an unused reservation can be cancelled.'))
        if self.event_ids.filtered(lambda item: item.action == 'cancellation_used'):
            raise UserError(_('Only an unused reservation can be cancelled.'))
        self._set_workflow({'decision': 'cancellation_requested'})
        self._record_event('cancellation_requested', self.env.user.display_name, self.counted_pieces)

    def _get_or_create_corrected_source(self, quantity):
        self.ensure_one()
        line = self.sudo()
        if line.corrected_source_id:
            return line.corrected_source_id
        source = line.correction_id.source_id
        unit = line.corrected_uom_id
        price, purchase_price = line.corrected_price, line.corrected_purchase_price
        if (not unit or not unit.active or unit not in source.product_id.uom_ids or unit.factor <= 0
                or any(not isfinite(value) or value < 0 for value in (price, purchase_price))):
            raise ValidationError(_('Select a valid product unit and verify the selling and purchase prices.'))
        sources = self.env['ab_product_source'].sudo()
        basis = sources._unit_basis(source.product_id, unit)
        if min(basis['basis_box_factor'], basis['basis_physical_per_box'], basis['basis_unit_factor']) <= 0:
            raise ValidationError(_('The corrected unit is missing a verified conversion basis.'))
        corrected = sources.create(dict(
            product_id=source.product_id.id, uom_id=unit.id, exp_date=source.exp_date,
            qty=float(quantity) * basis['basis_box_factor'] / (
                basis['basis_physical_per_box'] * basis['basis_unit_factor']),
            bonus=0, price=price, purchase_price=purchase_price, extra_discount_percentage=0,
            taxes_ids=[fields.Command.set(source.taxes_ids.ids)],
            source_model=line._name,
        ))
        line._set_workflow({'corrected_source_id': corrected.id, 'corrected_reference': f'{source.id}-C{line.id:02d}'})
        return corrected

    def action_convert_reservation(self):
        self.ensure_one()
        self._lock_correction_stock()
        line = self.sudo()
        if line.reservation_converted:
            return
        if line.decision != 'reserved' or not line.reservation_reference:
            raise UserError(_('Wait for the original batch reservation before correcting it.'))
        source = line.correction_id.source_id
        self.env['ab_purchase_notice_header']._lock_submission_rows(source)
        receiver = self.env['ab_sales_sync_request']
        ledger = receiver._transfer_engine('ab_inventory')
        credits = ledger._pending_batch_credits(line.store_id, source).get(source.id, [])
        credits = [(move, stock_piece_quantity(round(qty, 6))) for move, qty in credits
                   if move.header_ref == line.reservation_reference and qty > 0]
        quantity = sum(qty for move, qty in credits)
        if not quantity:
            raise ValidationError(_('No verified balance remains in the original reservation.'))
        corrected = line._get_or_create_corrected_source(quantity)
        reference = line._correction_ref()
        header = receiver._transfer_engine('ab_inventory_header').create(dict(
            header_ref=reference, model_ref=line._name, res_id=line.id, store_id=line.store_id.id,
        ))
        ledger.create([
            dict(header_id=move.header_id, header_ref=move.header_ref, source_id=source.id,
                 store_id=line.store_id.id, status='pending_main', qty=-stock_piece_payload(qty))
            for move, qty in credits
        ])
        credit = ledger.create(dict(
            header_id=header.id, header_ref=reference, source_id=corrected.id, store_id=line.store_id.id,
            status='pending_main', qty=stock_piece_payload(quantity),
        ))
        line._set_workflow({'closed': False})
        line._log_stock_event('converted', quantity, credit)

    def action_stage_correction(self):
        self.ensure_one()
        self._lock_correction_stock()
        line = self.sudo()
        if not line.corrected_source_id or line.closed:
            raise UserError(_('Create the corrected batch before staging a release.'))
        try:
            quantity = stock_piece_quantity(line.release_pieces)
        except ValueError:
            raise ValidationError(_('Enter a valid physical release quantity.')) from None
        if not quantity or quantity < 0 or quantity > line._corrected_pending_balance():
            raise ValidationError(_('Enter a release quantity no greater than the corrected pending balance.'))
        receiver = self.env['ab_sales_sync_request']
        if receiver._standalone_pending_enrollments(line.store_id) != line.replica_id:
            raise ValidationError(_('The store receipt enrollment changed. Review the correction before releasing it.'))
        converted = line.event_ids.filtered(lambda event: event.action == 'converted').movement_id
        reference = f'{line._correction_ref()}/{uuid4()}'
        headers = receiver._transfer_engine('ab_inventory_header')
        header = headers.create(dict(header_ref=reference, model_ref=line._name, res_id=line.id,
                                     store_id=line.store_id.id, to_store_id=line.store_id.id))
        ledger = receiver._transfer_engine('ab_inventory')
        ledger.create(dict(
            header_id=converted.header_id, header_ref=line._correction_ref(), source_id=line.corrected_source_id.id,
            store_id=line.store_id.id, qty=-stock_piece_payload(quantity), status='pending_main',
        ))
        release = ledger.create(dict(
            header_id=header.id, header_ref=reference, source_id=line.corrected_source_id.id,
            store_id=line.store_id.id, qty=stock_piece_payload(quantity), status='pending_store',
        ))
        line._set_workflow({'release_pieces': 0})
        line._log_stock_event('released', quantity, release)

    def action_close_correction(self):
        self.ensure_one()
        self._lock_correction_stock()
        line = self.sudo()
        releases = line.event_ids.filtered(lambda event: event.action in ('released', 'quarantine_resale'))
        if ((line.decision == 'reserved' and not line.reservation_converted)
                or not line.corrected_source_id or line._corrected_pending_balance() or not releases
                or any(event.movement_id.status not in ('saved', 'cancelled') for event in releases)
                or any(event.movement_id.status == 'saved' and not event.received_at for event in releases)):
            raise UserError(_('Resolve the pending balance and verify the Branch receipts before closing.'))
        if not line.closed:
            line._set_workflow({'closed': True})
            line._record_event('closed', self.env.user.display_name)

    def _log_stock_event(self, action, quantity, movement, actor=None):
        self.ensure_one()
        self.env['ab_inventory_correction_event'].sudo().create(dict(
            line_id=self.id, action=action, actor=actor or self.env.user.display_name,
            quantity=stock_piece_payload(quantity), movement_id=movement.id,
        ))


class InventoryCorrectionReleaseEvent(models.Model):
    _inherit = 'ab_inventory_correction_event'

    action = fields.Selection(selection_add=[
        ('converted', 'Corrected Batch Created'), ('released', 'Correction Released'),
        ('recalled', 'Unreceived Release Recalled'), ('received', 'Branch Receipt Acknowledged'),
        ('closed', 'Correction Closed'), ('quarantined', 'Customer Return Quarantined'),
    ], ondelete={state: 'cascade' for state in ('converted', 'released', 'recalled', 'received', 'closed', 'quarantined')})
    movement_id = fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')
    release_header_id = fields.Integer(related='movement_id.header_id', store=True, index=True, readonly=True)
    movement_status = fields.Selection(related='movement_id.status', readonly=True)
    received_at = fields.Datetime(compute='_compute_received_at')

    @api.depends('line_id.event_ids.action', 'line_id.event_ids.movement_id')
    def _compute_received_at(self):
        for event in self:
            receipt = event.line_id.event_ids.filtered(
                lambda item: item.action == 'received' and item.movement_id == event.movement_id
            )[:1]
            event.received_at = receipt.create_date

    def action_recall_release(self):
        self.ensure_one()
        self.check_access('read')
        self.line_id._lock_correction_stock()
        event = self.sudo()
        move = event.movement_id
        move.invalidate_recordset()
        if event.action != 'released' or move.status != 'pending_store':
            raise UserError(_('Only an unreceived correction release can be recalled.'))
        line = event.line_id
        receiver = self.env['ab_sales_sync_request']
        ledger = receiver._transfer_engine('ab_inventory')
        converted = line.event_ids.filtered(lambda item: item.action == 'converted').movement_id
        ledger.browse(move.id).write({'status': 'cancelled'})
        ledger.create(dict(
            header_id=converted.header_id, header_ref=line._correction_ref(), source_id=line.corrected_source_id.id,
            store_id=line.store_id.id, qty=move.qty, status='pending_main',
        ))
        line._log_stock_event('recalled', stock_piece_quantity(move.qty), move)


class InventoryCorrectionReceiptAcknowledgement(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def inventory_management_receipts_applied(self, serial, origin, store, receipts):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if (not isinstance(receipts, list) or len(receipts) > 100
                or any(type(item) is not int or item <= 0 for item in receipts)):
            raise ValidationError(_('Invalid correction receipt acknowledgement.'))
        self._transfer_lock(selected)
        events = self.env['ab_inventory_correction_event'].sudo()
        releases = events.search([
            ('action', 'in', ['released', 'quarantine_resale']), ('release_header_id', 'in', receipts),
            ('line_id.replica_id', '=', replica.id), ('line_id.store_id', '=', selected.id),
            ('movement_id.status', '=', 'saved'),
        ])
        for event in releases.filtered(lambda item: not item.received_at):
            event.line_id._log_stock_event('received', stock_piece_quantity(event.quantity), event.movement_id)
        return {'store': store, 'receipts': list(set(releases.mapped('release_header_id')))}
