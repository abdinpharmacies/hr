from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.ab_transfer.models.workflow import _uuid


class InventoryCorrection(models.Model):
    _name = 'ab_inventory_correction'
    _description = 'Inventory Correction'
    _rec_name = 'source_id'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    source_id = fields.Many2one('ab_product_source', string='Original Batch', required=True, ondelete='restrict', index=True)
    reason = fields.Text(required=True)
    line_ids = fields.One2many('ab_inventory_correction_line', 'correction_id', string='Stores', bypass_search_access=True)
    company_store_ids = fields.Many2many('ab_store', string='Company Stores', compute='_compute_company_stores')
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('withdrawn', 'Withdrawn')],
                             required=True, default='draft', readonly=True, copy=False)
    requested_by = fields.Many2one('res.users', readonly=True, copy=False)

    @api.depends('company_id')
    @api.depends_context('uid', 'company')
    def _compute_company_stores(self):
        companies = self.company_id & self.env.companies
        stores = self.env['ab_store'].sudo().search([
            ('sales_company_id', 'in', companies.ids), ('active', '=', True),
        ])
        by_company = stores.grouped('sales_company_id')
        for request in self:
            request.company_store_ids = by_company.get(request.company_id, stores.browse())

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('state', 'draft') != 'draft' or vals.get('requested_by') for vals in vals_list):
            raise AccessError(_('Create a draft correction first.'))
        records = super().create([dict(vals, state='draft', requested_by=False) for vals in vals_list])
        records._check_correction_scope()
        return records

    def write(self, vals):
        self._check_correction_scope()
        self.lock_for_update()
        self.invalidate_recordset()
        if set(vals) - self._draft_correction_fields() or any(row.state != 'draft' for row in self):
            raise AccessError(_('Only draft corrections can be edited.'))
        result = super().write(vals)
        self._check_correction_scope()
        return result

    def _draft_correction_fields(self):
        return {'company_id', 'source_id', 'reason', 'line_ids'}

    def _set_request_workflow(self, vals):
        return super(InventoryCorrection, self.sudo()).write(vals)

    def _prepare_hold(self):
        return True

    def _check_correction_scope(self):
        self._check_manager_scope()

    def _check_manager_scope(self):
        self.check_access('read')
        if not self.env.user.has_group('ab_inventory_management.group_inventory_management_manager'):
            raise AccessError(_('Inventory Management Manager access is required.'))
        self.source_id.check_access('read')
        for request in self:
            request._check_store_company(request.line_ids.store_id)

    def _check_store_company(self, stores):
        store_companies = stores.sudo().sales_company_id
        if any(request.company_id not in self.env.companies or store_companies - request.company_id
               for request in self) or stores.sudo().filtered(lambda store: not store.sales_company_id):
            raise AccessError(_('Select stores in the correction company.'))

    def action_request_hold(self):
        self.ensure_one()
        self._check_manager_scope()
        self.lock_for_update()
        self.invalidate_recordset()
        if self.state != 'draft' or not self.line_ids or not (self.reason or '').strip():
            raise ValidationError(_('Select at least one store and enter a reason before requesting a hold.'))
        receiver = self.env['ab_sales_sync_request']
        receiver._transfer_lock(self.line_ids.store_id)
        self.invalidate_recordset()
        if self.state != 'draft':
            raise UserError(_('The correction changed. Refresh it and try again.'))
        lines = self.env['ab_inventory_correction_line'].sudo()
        if lines.search_count([('store_id', 'in', self.line_ids.store_id.ids),
                               ('correction_id.source_id', '=', self.source_id.id),
                               ('correction_id.state', '=', 'active'), ('closed', '=', False)]):
            raise ValidationError(_('This batch is already on hold at a selected store.'))
        self._prepare_hold()
        enrollments = []
        for line in self.line_ids.sudo():
            store = line.store_id
            replica = receiver._transfer_enrollments(store)
            if len(replica) != 1 or not (store.active and store.allow_sale and store.allow_transfer):
                raise ValidationError(_('Every selected store needs one enrolled transfer replica.'))
            enrollments.append((line, replica))
        for line, replica in enrollments:
            line._set_workflow({'replica_id': replica.id, 'hold_key': str(uuid4()), 'version': 1})
        super(InventoryCorrection, self.sudo()).write({'state': 'active', 'requested_by': self.env.uid})
        self.line_ids.sudo()._record_event('requested', self.env.user.display_name)

    def action_withdraw_hold(self):
        self.ensure_one()
        self._check_manager_scope()
        self.lock_for_update()
        self.env['ab_sales_sync_request']._transfer_lock(self.line_ids.store_id)
        self.invalidate_recordset()
        self.line_ids.invalidate_recordset()
        if (self.state != 'active'
                or self.line_ids.filtered(lambda line: line.decision in ('approved', 'reserved', 'cancellation_requested'))
                or self.line_ids.sudo().event_ids.filtered(lambda event: event.action == 'reserved')):
            raise UserError(_('A hold can be withdrawn only before any store approves a reservation.'))
        super(InventoryCorrection, self.sudo()).write({'state': 'withdrawn'})
        for line in self.line_ids.sudo():
            line._set_workflow({'version': line.version + 1})
        self.line_ids.sudo()._record_event('withdrawn', self.env.user.display_name)


class InventoryCorrectionLine(models.Model):
    _name = 'ab_inventory_correction_line'
    _description = 'Inventory Correction Store'

    correction_id = fields.Many2one('ab_inventory_correction', required=True, ondelete='restrict', index=True)
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict', index=True)
    company_id = fields.Many2one(related='correction_id.company_id', store=True, index=True)
    replica_id = fields.Many2one('ab_replica_db', readonly=True, copy=False, ondelete='restrict')
    hold_key = fields.Char(readonly=True, copy=False, index=True)
    version = fields.Integer(readonly=True, copy=False)
    acknowledged_version = fields.Integer(readonly=True, copy=False)
    acknowledged_at = fields.Datetime(readonly=True, copy=False)
    delivered = fields.Boolean(compute='_compute_delivered')
    in_transit_count = fields.Integer(string='In-Transit Transfers', compute='_compute_in_transit_count')
    decision = fields.Selection([
        ('awaiting', 'Awaiting Store Review'), ('disputed', 'Discrepancy'), ('zero', 'Zero Stock'),
        ('approved', 'Reservation Pending'), ('reserved', 'Reserved'), ('refused', 'Reservation Refused'),
        ('cancellation_requested', 'Cancellation Requested'), ('cancelled', 'Reservation Cancelled'),
    ], default='awaiting', required=True, readonly=True, copy=False)
    counted_pieces = fields.Integer(string='Physical Count', readonly=True, copy=False)
    discrepancy = fields.Text(readonly=True, copy=False)
    reservation_reference = fields.Char(readonly=True, copy=False)
    corrected_source_id = fields.Many2one('ab_product_source', string='Corrected Batch', readonly=True, copy=False)
    event_ids = fields.One2many('ab_inventory_correction_event', 'line_id', string='History')

    _store_once = models.Constraint('UNIQUE(correction_id, store_id)', 'Select each store only once.')
    _hold_key_once = models.Constraint('UNIQUE(hold_key)', 'The hold reference already exists.')

    @api.depends('version', 'acknowledged_version')
    def _compute_delivered(self):
        for line in self:
            line.delivered = bool(line.version and line.acknowledged_version == line.version)

    def _compute_in_transit_count(self):
        transfers = self.env['ab_transfer_line'].sudo().search([
            ('batch_reference', 'in', self.correction_id.source_id.ids), ('header_status', '=', 'pending'),
            '|', ('header_id.from_store_id', 'in', self.store_id.ids), ('header_id.to_store_id', 'in', self.store_id.ids),
        ])
        for line in self:
            line.in_transit_count = len(transfers.filtered(lambda transfer: (
                transfer.batch_reference == line.correction_id.source_id.id
                and line.store_id in (transfer.header_id.from_store_id | transfer.header_id.to_store_id)
                and transfer.qty_sent > transfer.qty_received + transfer.qty_rejected
            )).header_id)

    def action_request_recount(self):
        self.ensure_one()
        self._lock_correction_stock()
        if self.decision not in ('disputed', 'zero'):
            raise UserError(_('Request a recount after reviewing a discrepancy or zero count.'))
        self._set_workflow({'decision': 'awaiting', 'version': self.version + 1})
        self._record_event('recount', self.env.user.display_name, self.counted_pieces)

    @api.model_create_multi
    def create(self, vals_list):
        if any(set(vals) - {'correction_id', 'store_id'} for vals in vals_list):
            raise AccessError(_('Only the correction workflow can set store progress.'))
        requests = self.env['ab_inventory_correction'].browse([vals['correction_id'] for vals in vals_list])
        requests._check_correction_scope()
        requests.lock_for_update()
        requests.invalidate_recordset()
        if any(request.state != 'draft' for request in requests):
            raise AccessError(_('Only draft corrections can be edited.'))
        for vals in vals_list:
            requests.browse(vals['correction_id'])._check_store_company(self.env['ab_store'].browse(vals.get('store_id')))
        lines = super().create([
            dict(vals, replica_id=False, hold_key=False, version=0, acknowledged_version=0,
                 acknowledged_at=False, decision='awaiting', counted_pieces=0, discrepancy=False,
                 reservation_reference=False, corrected_source_id=False, event_ids=[],
                 corrected_uom_id=False, corrected_reference=False, corrected_price=0,
                 corrected_purchase_price=0, release_pieces=0, closed=False)
            for vals in vals_list
        ])
        requests._check_correction_scope()
        return lines

    def write(self, vals):
        requests = self.correction_id
        requests._check_correction_scope()
        requests.lock_for_update()
        requests.invalidate_recordset()
        if set(vals) - {'store_id'} or any(line.correction_id.state != 'draft' for line in self):
            raise AccessError(_('Only draft corrections can be edited.'))
        if 'store_id' in vals:
            requests._check_store_company(self.env['ab_store'].browse(vals['store_id']))
        result = super().write(vals)
        self.correction_id._check_correction_scope()
        return result

    def action_remove_draft_store(self):
        self.ensure_one()
        self.check_access('write')
        request = self.correction_id
        request._check_correction_scope()
        # Serialize with Request Hold and other draft edits.
        request.lock_for_update()
        request.invalidate_recordset(['state', 'line_ids'])
        self.invalidate_recordset(['version', 'event_ids'])
        request._check_correction_scope()
        if request.state != 'draft' or self.version or self.event_ids:
            raise AccessError(_('Only draft corrections can be edited.'))
        # Managers have no general unlink right on store lines or their history.
        self.sudo().unlink()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _set_workflow(self, vals):
        return super(InventoryCorrectionLine, self.sudo()).write(vals)

    def _record_event(self, action, actor, quantity=0):
        self.env['ab_inventory_correction_event'].sudo().create([
            {'line_id': line.id, 'action': action, 'actor': actor, 'quantity': quantity}
            for line in self
        ])

    def _hold_payload(self):
        self.ensure_one()
        request = self.correction_id
        source = request.source_id
        return dict(key=self.hold_key, version=self.version, active=request.state == 'active',
                    batch=source.id, product=source.product_id.code, reason=request.reason,
                    decision=self.decision, quantity=self.counted_pieces, discrepancy=self.discrepancy or '')


class InventoryCorrectionEvent(models.Model):
    _name = 'ab_inventory_correction_event'
    _description = 'Inventory Correction History'
    _order = 'id desc'

    line_id = fields.Many2one('ab_inventory_correction_line', required=True, ondelete='restrict', index=True)
    action = fields.Selection([
        ('requested', 'Hold Requested'), ('acknowledged', 'Hold Acknowledged'),
        ('withdrawn', 'Hold Withdrawn'), ('approved', 'Store Approved'), ('recount', 'Recount Requested'),
        ('disputed', 'Discrepancy Reported'), ('zero', 'Zero Stock Reported'),
        ('reserved', 'Original Batch Reserved'), ('refused', 'Reservation Refused'),
        ('cancellation_requested', 'Cancellation Requested'), ('cancelled', 'Reservation Cancelled'),
        ('cancellation_used', 'Reservation Already Used'),
    ], required=True, readonly=True)
    actor = fields.Char(required=True, readonly=True)
    quantity = fields.Float(string='Physical Quantity', digits=(16, 6), readonly=True)

    def write(self, vals):
        raise AccessError(_('Correction history is read-only.'))

    @api.ondelete(at_uninstall=False)
    def _keep_history(self):
        raise AccessError(_('Correction history is read-only.'))


class InventoryCorrectionReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    def _correction_lines(self, replica, store):
        return self.env['ab_inventory_correction_line'].sudo().search([
            ('replica_id', '=', replica.id), ('store_id', '=', store.id), ('version', '>', 0),
        ])

    @api.model
    def inventory_management_holds(self, serial, origin, store):
        replica, selected = self._price_scope(serial, origin, store)
        lines = self._visible_correction_lines(replica, selected)
        return {'store': store, 'holds': [line._hold_payload() for line in lines]}

    @api.model
    def inventory_management_acknowledge(self, serial, origin, store, versions):
        replica, selected = self._price_scope(serial, origin, store)
        if (not isinstance(versions, dict) or len(versions) > 100
                or any(not isinstance(key, str) or type(version) is not int for key, version in versions.items())):
            raise ValidationError(_('Invalid hold acknowledgement.'))
        self._transfer_lock(selected)
        for line in self._visible_correction_lines(replica, selected):
            if versions.get(line.hold_key) == line.version and not line.delivered:
                line._set_workflow({'acknowledged_version': line.version, 'acknowledged_at': fields.Datetime.now()})
                line._record_event('acknowledged', self.env.user.display_name)
        return {'store': store}

    @api.model
    def inventory_management_decide(self, serial, origin, store, key, version, quantity, reason, operator):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if (not isinstance(key, str) or type(version) is not int or type(quantity) is not int
                or not 0 <= quantity < 2**31 or not isinstance(reason, str) or len(reason) > 4000
                or not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512):
            raise ValidationError(_('Invalid hold decision.'))
        self._transfer_lock(selected)
        line = self._correction_lines(replica, selected).filtered(lambda item: item.hold_key == key)
        if not line or line.correction_id.state != 'active' or line.version != version or not line.delivered:
            raise ValidationError(_('Refresh the hold before submitting a decision.'))
        decision = 'disputed' if reason.strip() else 'approved' if quantity else 'zero'
        if line.decision in ('approved', 'reserved', 'refused', 'cancellation_requested', 'cancelled'):
            if decision != 'approved' or line.counted_pieces != quantity:
                raise ValidationError(_('This decision already belongs to a reservation.'))
        elif line.decision == 'disputed' and decision != 'disputed':
            raise ValidationError(_('Wait for Central to request a recount.'))
        elif (line.decision, line.counted_pieces, line.discrepancy or '') != (decision, quantity, reason.strip()):
            line._set_workflow({'decision': decision, 'counted_pieces': quantity, 'discrepancy': reason.strip()})
            line._record_event(decision, operator.strip(), quantity)
        return line._hold_payload()

    @api.model
    def post_stock_reservation(self, serial, origin, store, event):
        if not isinstance(event, dict) or event.get('action') not in ('reserve', 'cancel_reservation'):
            return super().post_stock_reservation(serial, origin, store, event)
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        self._transfer_lock(selected)
        lines = self._correction_lines(replica, selected)
        line = lines.filtered(lambda item: item.hold_key == event.get('key'))
        if event['action'] == 'reserve':
            if set(event) != {'action', 'key', 'token', 'lines', 'description'}:
                return super().post_stock_reservation(serial, origin, store, event)
            self._validate_reservation_payload(event)
            if line:
                expected = line.correction_id.source_id.id
                if (line.correction_id.state != 'active' or not line.delivered
                        or line.decision not in ('approved', 'reserved', 'refused', 'cancellation_requested', 'cancelled') or len(event['lines']) != 1
                        or event['lines'][0]['batch'] != expected
                        or event['lines'][0]['pieces'] != line.counted_pieces):
                    raise ValidationError(_('The reservation does not match the approved batch hold.'))
            else:
                held = lines.filtered(lambda item: item.correction_id.state == 'active').correction_id.source_id
                if set(held.ids).intersection(row['batch'] for row in event['lines']):
                    raise ValidationError(_('Reserve a held batch from its correction request.'))
        elif line and (line.reservation_converted or line.decision not in ('cancellation_requested', 'cancelled')):
            # Replays of an already refused cancellation must return the original
            # result without getting a second chance to change the reservation.
            journal = self._transfer_engine('ab_transfer_report_event').search([
                ('replica_id', '=', replica.id), ('token', '=', _uuid(event.get('token'))),
            ], limit=1)
            if (not journal or journal.event != event or journal.result.get('reference') != line.reservation_reference
                    or journal.result.get('store') != store):
                raise ValidationError(_('Resolve the reservation from its correction request.'))
        result = super().post_stock_reservation(serial, origin, store, event)
        if line and event['action'] == 'reserve' and line.decision == 'approved':
            line._set_workflow({'decision': result['state'], 'reservation_reference': result['reference']})
            line._record_event(result['state'], self.env.user.display_name, line.counted_pieces)
        if line and event['action'] == 'cancel_reservation' and line.decision == 'cancellation_requested':
            if result['state'] == 'cancelled':
                line._set_workflow({'decision': 'cancelled'})
                line._record_event('cancelled', self.env.user.display_name, line.counted_pieces)
            else:
                line._set_workflow({'decision': 'reserved'})
                line._record_event('cancellation_used', self.env.user.display_name, line.counted_pieces)
        return result
