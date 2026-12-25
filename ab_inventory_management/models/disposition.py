from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_quantity, stock_piece_payload


from .quarantine import _QUARANTINE_OFFSET


class QuarantineDispositionEvent(models.Model):
    _inherit = 'ab_inventory_correction_event'

    action = fields.Selection(selection_add=[
        ('quarantine_resale', 'Quarantine Resale Approved'),
        ('disposal_requested', 'Quarantine Disposal Approved'),
        ('disposed', 'Quarantine Disposal Confirmed'),
    ], ondelete={state: 'cascade' for state in ('quarantine_resale', 'disposal_requested', 'disposed')})
    disposition = fields.Selection([
        ('held', 'In Quarantine'), ('awaiting_receipt', 'Awaiting Corrected Receipt'),
        ('released', 'Released from Quarantine'), ('awaiting_disposal', 'Awaiting Disposal'),
        ('disposed', 'Disposed'),
    ], compute='_compute_disposition')
    disposal_reference = fields.Char(compute='_compute_disposition')

    def _disposition_headers(self):
        return self.env['ab_inventory_header'].sudo().browse(self.sudo().movement_id.mapped('header_id')).exists()

    @api.depends('action', 'movement_id.status', 'line_id.event_ids.action', 'line_id.event_ids.movement_id.status')
    def _compute_disposition(self):
        by_move = {}
        audited = self.sudo().line_id.event_ids.filtered(
            lambda item: item.action in ('quarantine_resale', 'disposal_requested', 'disposed')
        )
        headers = {header.id: header for header in audited._disposition_headers()}
        for item in audited.sorted('id'):
            if item.action == 'disposal_requested':
                by_move[item.movement_id.id] = ('awaiting_disposal', False)
                continue
            header = headers.get(item.movement_id.header_id)
            if not header:
                continue
            data = (header.json_metadata or {}).get('quarantine', {})
            original = data.get('central_movement')
            if item.action == 'disposed':
                by_move[original] = ('disposed', header.stock_move_reason)
            elif item.movement_id.status in ('pending_store', 'saved'):
                by_move[original] = ('released' if item.received_at else 'awaiting_receipt', False)
        for event in self:
            state, reference = by_move.get(event.movement_id.id, ('held', False))
            event.disposition = state if event.action == 'quarantined' else False
            event.disposal_reference = reference if event.action == 'quarantined' else False

    def _checked_quarantine(self):
        self.ensure_one()
        self.check_access('read')
        self.line_id._lock_correction_stock()
        event = self.sudo()
        event.invalidate_recordset(['disposition'])
        original = event.movement_id
        line = event.line_id
        if (event.action != 'quarantined' or original.status != 'quarantined'
                or original.qty <= 0 or original.source_id != line.correction_id.source_id
                or original.store_id != line.store_id or original.db_serial != line.replica_id.db_serial
                or event.disposition != 'held'):
            raise UserError(_('Select an unresolved customer return in quarantine.'))
        return event, original

    def action_approve_quarantine_resale(self):
        event, original = self._checked_quarantine()
        line = event.line_id
        quantity = stock_piece_quantity(original.qty)
        corrected = line._get_or_create_corrected_source(quantity)
        today = fields.Date.context_today(self)
        if (corrected.product_id != original.product_id or not corrected.uom_id.active
                or (corrected.exp_date and corrected.exp_date < today)):
            raise ValidationError(_('Resale requires a verified, unexpired corrected batch for the same product.'))
        receiver = self.env['ab_sales_sync_request']
        if receiver._standalone_pending_enrollments(line.store_id) != line.replica_id:
            raise ValidationError(_('The store receipt enrollment changed. Review the correction before releasing it.'))
        reference = f'{line._correction_ref()}/quarantine/{original.res_id}/{uuid4()}'
        headers = receiver._transfer_engine('ab_inventory_header')
        header = headers.create(dict(
            header_ref=reference, model_ref=line._name, res_id=line.id,
            store_id=line.store_id.id, to_store_id=line.store_id.id,
            json_metadata={'quarantine': {'central_movement': original.id, 'branch_movement': original.res_id}},
        ))
        credit = receiver._transfer_engine('ab_inventory').create(dict(
            header_id=header.id, header_ref=reference, source_id=corrected.id, store_id=line.store_id.id,
            qty=stock_piece_payload(quantity), status='pending_store',
        ))
        line._set_workflow({'closed': False})
        event._record_disposition('quarantine_resale', quantity, credit)

    def action_approve_quarantine_disposal(self):
        event, original = self._checked_quarantine()
        event._record_disposition('disposal_requested', stock_piece_quantity(original.qty), original)

    def _record_disposition(self, action, quantity, movement, actor=None):
        return self.sudo().create(dict(
            line_id=self.line_id.id, action=action, actor=actor or self.env.user.display_name,
            quantity=stock_piece_payload(quantity), movement_id=movement.id,
        ))

    def action_recall_release(self):
        self.ensure_one()
        if self.action != 'quarantine_resale':
            return super().action_recall_release()
        self.check_access('read')
        self.line_id._lock_correction_stock()
        move = self.sudo().movement_id
        move.invalidate_recordset()
        if move.status != 'pending_store':
            raise UserError(_('Only an unreceived correction release can be recalled.'))
        ledger = self.env['ab_sales_sync_request']._transfer_engine('ab_inventory')
        ledger.browse(move.id).write({'status': 'cancelled'})
        self._record_disposition('recalled', stock_piece_quantity(move.qty), move)

    def _post_quarantine_offset(self, original, *, reference, reason):
        receiver = self.env['ab_sales_sync_request']
        headers = receiver._transfer_engine('ab_inventory_header')
        header = headers.create(dict(
            header_ref=reference, model_ref=self.line_id._name, res_id=self.line_id.id,
            store_id=original.store_id.id, stock_move_reason=reason,
            json_metadata={'quarantine': {'central_movement': original.id, 'branch_movement': original.res_id}},
        ))
        ledger = receiver._transfer_engine('ab_inventory').with_context(_inventory_quarantine_offset=_QUARANTINE_OFFSET)
        return ledger.create(dict(
            header_id=header.id, header_ref=reference, source_id=original.source_id.id,
            store_id=original.store_id.id, qty=-original.qty, status='quarantined',
        ))


class QuarantineDispositionReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    def _store_disposal_events(self, replica, store):
        return self.env['ab_inventory_correction_event'].sudo().search([
            ('action', 'in', ['disposal_requested', 'disposed']), ('line_id.store_id', '=', store.id),
            ('line_id.replica_id', '=', replica.id),
        ])

    def _disposal_payload(self, events, approval):
        original = approval.movement_id
        done = events.filtered(lambda event: event.action == 'disposed'
                               and event.movement_id.header_ref == f'quarantine-disposal/{original.id}')[:1]
        headers = done._disposition_headers()
        return dict(
            movement=original.res_id, batch=original.source_id.id, quantity=stock_piece_payload(original.qty),
            product=original.product_id.code, state='disposed' if done else 'approved',
            reference=headers.stock_move_reason if done else '',
        )

    @api.model
    def inventory_management_disposals(self, serial, origin, store):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        events = self._store_disposal_events(replica, selected)
        return {'store': store, 'disposals': [self._disposal_payload(events, event)
                                              for event in events.filtered(lambda item: item.action == 'disposal_requested')]}

    @api.model
    def inventory_management_confirm_disposal(self, serial, origin, store, movement, reference, operator):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if (type(movement) is not int or movement <= 0 or not isinstance(reference, str)
                or not 0 < len(reference.strip()) <= 200
                or not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512):
            raise ValidationError(_('Enter the reference of the completed authorized disposal.'))
        self._transfer_lock(selected)
        events = self._store_disposal_events(replica, selected)
        approval = events.filtered(lambda item: item.action == 'disposal_requested'
                                   and item.movement_id.res_id == movement
                                   and item.movement_id.db_serial == replica.db_serial)
        if len(approval) != 1:
            raise AccessError(_('Central has not approved disposal of this return.'))
        payload = self._disposal_payload(events, approval)
        if payload['state'] == 'disposed':
            if payload['reference'] != reference.strip():
                raise ValidationError(_('This disposal was confirmed with a different reference.'))
            return payload
        original = approval.movement_id
        offset = approval._post_quarantine_offset(
            original, reference=f'quarantine-disposal/{original.id}', reason=reference.strip(),
        )
        approval._record_disposition('disposed', stock_piece_quantity(original.qty), offset, operator.strip())
        return dict(payload, state='disposed', reference=reference.strip())

    @api.model
    def receive_standalone_pending_stock(self, serial, origin, store, header_id, revision, operator,
                                         registration=False):
        result = super().receive_standalone_pending_stock(serial, origin, store, header_id, revision, operator,
                                                          registration=registration)
        if result.get('state') != 'saved':
            return result
        event = self.env['ab_inventory_correction_event'].sudo().search([
            ('action', '=', 'quarantine_resale'), ('release_header_id', '=', header_id),
        ], limit=1)
        if event:
            header = event._disposition_headers()
            original = self.env['ab_inventory'].sudo().browse(header.json_metadata['quarantine']['central_movement'])
            ref = f'quarantine-resale/{header_id}'
            if not self.env['ab_inventory'].sudo().search_count([
                ('store_id', '=', original.store_id.id), ('header_ref', '=', ref),
            ]):
                event._post_quarantine_offset(original, reference=ref, reason=_('Corrected quarantine receipt'))
        return result
