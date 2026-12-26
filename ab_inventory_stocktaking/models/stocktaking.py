import json
from decimal import Decimal
from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from ..allocation import digest, number


ENGINE = object()


def engine(records):
    return records.sudo().with_context(_stocktaking_engine=ENGINE)


def check_engine(records):
    if not records.env.su or records.env.context.get('_stocktaking_engine') is not ENGINE:
        raise AccessError(records.env._('Use the stocktaking workflow.'))


class Document(models.Model):
    _name = 'ab_stocktaking_document'
    _description = 'Received Stocktaking Document'
    _order = 'id desc'

    name = fields.Char(required=True, readonly=True, index=True)
    replica_id = fields.Many2one('ab_replica_db', required=True, readonly=True, ondelete='restrict')
    db_serial = fields.Integer(required=True, readonly=True, index=True)
    source_document = fields.Integer(required=True, readonly=True)
    source_session = fields.Integer(required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='restrict', index=True)
    correction_id = fields.Many2one('ab_stocktaking_document', readonly=True, ondelete='restrict')
    posted_at = fields.Datetime(required=True, readonly=True)
    branch_actor = fields.Integer(required=True, readonly=True)
    received_at = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
    state = fields.Selection([('received', 'Received'), ('reconciled', 'Reconciled')],
                             default='received', required=True, readonly=True, index=True)
    reconciled_by = fields.Many2one('res.users', readonly=True, ondelete='restrict')
    reconciled_at = fields.Datetime(readonly=True)
    fingerprint = fields.Char(required=True, readonly=True)
    envelope = fields.Json(required=True, readonly=True, groups='base.group_system')
    line_ids = fields.One2many('ab_stocktaking_line', 'document_id', string='Count Lines')

    _identity_unique = models.Constraint('UNIQUE(db_serial, name)', 'This Branch document already exists.')
    _source_unique = models.Constraint('UNIQUE(db_serial, source_document)', 'This Branch document already exists.')

    def _positive_id(self, value):
        if type(value) is not int or not 0 < value < 2**31:
            raise ValidationError(_('Invalid stocktaking document.'))
        return value

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))

    @api.model
    def _assigned_store_ids(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            f'ab_inventory_stocktaking.reconciler_stores.{self.env.uid}', '[]')
        try:
            ids = json.loads(value)
            if not isinstance(ids, list) or any(type(item) is not int or item <= 0 for item in ids):
                return []
            return ids
        except (TypeError, ValueError):
            return []

    @api.model
    def configure_reconciler(self, user_id, store_ids):
        if not self.env.is_system():
            raise AccessError(_('Only Settings administrators can assign reconciliation stores.'))
        user = self.env['res.users'].browse(self._positive_id(user_id)).exists()
        if (len(user) != 1 or not user.active or user.share
                or not user.has_group('ab_inventory_stocktaking.group_stocktaking_reconciler')
                or not isinstance(store_ids, list)):
            raise ValidationError(_('Select a stocktaking reconciler and authorized stores.'))
        ids = sorted({self._positive_id(value) for value in store_ids})
        stores = self.env['ab_store'].browse(ids).exists()
        stores.check_access('read')
        if (set(stores.ids) != set(ids)
                or any(store.sudo().sales_company_id not in user.company_ids
                       or store.sudo().sales_company_id not in self.env.companies for store in stores)):
            raise AccessError(_('Select an authorized store.'))
        self.env['ir.config_parameter'].sudo().set_param(
            f'ab_inventory_stocktaking.reconciler_stores.{user.id}', json.dumps(ids))
        self.env.registry.clear_cache()
        return True

    def action_reconcile(self):
        if (self.env.user.has_group('ab_sales.group_sales_stock_api_poster')
                or (not self.env.is_system() and not self.env.user.has_group(
                    'ab_inventory_stocktaking.group_stocktaking_reconciler'))):
            raise AccessError(_('Stocktaking reconciliation access is required.'))
        self.check_access('read')
        assigned = self._assigned_store_ids()
        for document in self:
            if (document.company_id not in self.env.companies
                    or (not self.env.is_system() and document.store_id.id not in assigned)):
                raise AccessError(_('Select an authorized store.'))
        for document in self.sorted('id'):
            document.lock_for_update()
            document.invalidate_recordset()
            if document.state == 'received':
                engine(document).write(dict(state='reconciled', reconciled_by=self.env.uid,
                                             reconciled_at=fields.Datetime.now()))
        return True

    @api.model
    def receive_document(self, serial, origin, document):
        replica, stores = self.env['ab_sales_sync_request']._scope(serial, origin, write=True)
        if not isinstance(document, dict) or set(document) != {
                'schema', 'identity', 'document', 'session', 'store', 'company', 'correction',
                'posted_at', 'actor', 'lines'} or document['schema'] != 'stocktaking-1':
            raise ValidationError(_('Invalid stocktaking document.'))
        try:
            identity = str(UUID(document['identity']))
            if identity != document['identity']:
                raise ValueError('Invalid identity')
            posted_at = fields.Datetime.to_datetime(document['posted_at'])
            if not posted_at or posted_at > fields.Datetime.now():
                raise ValueError('Invalid date')
            fingerprint = digest(document)
        except (TypeError, ValueError, AttributeError):
            raise ValidationError(_('Invalid stocktaking document.')) from None
        selected = stores.filtered(lambda store: store.id == self._positive_id(document['store']))
        if len(selected) != 1 or selected.sudo().sales_company_id.id != self._positive_id(document['company']):
            raise AccessError(_('Select an authorized store.'))
        selected._advance_sales_stock_revision()
        receiver = engine(self)
        existing = receiver.search(fields.Domain('db_serial', '=', serial)
                                   & fields.Domain('name', '=', identity), limit=1)
        if existing:
            if existing.fingerprint != fingerprint:
                raise ValidationError(_('The original stocktaking identity was delivered with different data.'))
            return dict(identity=identity, state='received', fingerprint=fingerprint)
        rows = document['lines']
        if not isinstance(rows, list) or not 0 < len(rows) <= 20000:
            raise ValidationError(_('Invalid stocktaking document.'))
        correction = receiver.browse()
        if document['correction']:
            correction = receiver.search(fields.Domain('db_serial', '=', serial)
                                         & fields.Domain('name', '=', document['correction']), limit=1)
            if not correction:
                return dict(identity=identity, state='waiting_document')
            if correction.store_id != selected:
                raise ValidationError(_('Invalid stocktaking recovery reference.'))
        validated, groups, line_ids, allocation_ids, movement_ids = [], set(), set(), set(), set()
        used_recoveries, running_balances = {}, {}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                    'id', 'product', 'price', 'expiry', 'expected', 'counted', 'allocations'}:
                raise ValidationError(_('Invalid stocktaking document.'))
            line_id = self._positive_id(row['id'])
            product_id = self._positive_id(row['product'])
            try:
                price = number(row['price'], nonnegative=True)
                expected = number(row['expected'], nonnegative=True)
                counted = number(row['counted'], nonnegative=True)
                expiry = fields.Date.to_date(row['expiry']) if row['expiry'] else False
            except (TypeError, ValueError):
                raise ValidationError(_('Invalid stocktaking document.')) from None
            group = (product_id, price, expiry)
            if group in groups or line_id in line_ids or not isinstance(row['allocations'], list):
                raise ValidationError(_('Invalid stocktaking document.'))
            groups.add(group)
            line_ids.add(line_id)
            if len(row['allocations']) > 20000:
                raise ValidationError(_('Invalid stocktaking document.'))
            product = self.env['ab_product'].browse(product_id).exists()
            product.check_access('read')
            if len(product) != 1:
                raise ValidationError(_('Invalid stocktaking document.'))
            allocations, total = [], Decimal(0)
            for item in row['allocations']:
                if not isinstance(item, dict) or set(item) != {'id', 'source', 'quantity', 'movement', 'recovery'}:
                    raise ValidationError(_('Invalid stocktaking document.'))
                allocation_id = self._positive_id(item['id'])
                movement_id = self._positive_id(item['movement'])
                if allocation_id in allocation_ids or movement_id in movement_ids:
                    raise ValidationError(_('Invalid stocktaking document.'))
                allocation_ids.add(allocation_id)
                movement_ids.add(movement_id)
                source = self.env['ab_product_source'].browse(self._positive_id(item['source'])).exists()
                source.check_access('read')
                try:
                    quantity = number(item['quantity'])
                except ValueError:
                    raise ValidationError(_('Invalid stocktaking document.')) from None
                if (len(source) != 1 or source.product_id != product or source.exp_date != expiry
                        or source.basis_unit_factor <= 0 or source.basis_physical_per_box <= 0
                        or source.basis_box_factor <= 0 or not quantity
                        or (expiry and expiry < posted_at.date())
                        or abs(Decimal(str(source.price)) / Decimal(str(source.basis_unit_factor)) - price) > Decimal('0.000001')):
                    raise ValidationError(_('The batch does not match this stocktaking group.'))
                moves = self.env['ab_inventory'].sudo()
                at_batch = fields.Domain('store_id', '=', selected.id) & fields.Domain('source_id', '=', source.id)
                receipt = moves.search_count(at_batch & fields.Domain('status', '=', 'saved')
                                             & fields.Domain('qty', '>', 0)
                                             & ~fields.Domain('header_ref', '=like', 'stocktaking/%'), limit=1)
                if not receipt:
                    raise ValidationError(_('The batch has no verified receipt conversion.'))
                holds = moves.search(moves._transfer_hold_domain(selected)
                                     & fields.Domain('source_id', '=', source.id))
                correction_held = False
                if 'ab_inventory_correction_line' in self.env.registry:
                    correction_held = source in self.env['ab_inventory_correction_line']._active_batch_holds(
                        selected).correction_id.source_id
                if sum(holds.mapped('qty')) < 0 or correction_held:
                    raise ValidationError(_('This group has a pending stock hold; recount after it is resolved.'))
                if source.id not in running_balances:
                    rows_at_batch = moves.search(at_batch & fields.Domain('status', '=', 'saved'))
                    running_balances[source.id] = sum((number(move.qty) for move in rows_at_batch), Decimal(0))
                running_balances[source.id] += quantity
                if running_balances[source.id] < 0:
                    raise ValidationError(_('The exact Branch movement would overdraw a Central batch.'))
                recovery = self.env['ab_stocktaking_allocation']
                if item['recovery']:
                    reference = item['recovery']
                    if (not isinstance(reference, dict) or set(reference) != {'document', 'allocation'}
                            or quantity <= 0):
                        raise ValidationError(_('Invalid stocktaking recovery reference.'))
                    original = receiver.search(fields.Domain('db_serial', '=', serial)
                                               & fields.Domain('name', '=', reference['document']), limit=1)
                    if not original:
                        return dict(identity=identity, state='waiting_document')
                    recovery = original.line_ids.allocation_ids.filtered(
                        lambda allocation: allocation.source_allocation == self._positive_id(reference['allocation']))
                    if (len(recovery) != 1 or recovery.quantity >= 0 or recovery.source_id != source
                            or recovery.store_id != selected or recovery.line_id.product_id != product
                            or recovery.line_id.price != float(price) or recovery.line_id.expiry != expiry):
                        raise ValidationError(_('Invalid stocktaking recovery reference.'))
                    recovered = sum((number(value.quantity) for value in recovery.recovery_ids), Decimal(0))
                    used_recoveries[recovery.id] = used_recoveries.get(recovery.id, Decimal(0)) + quantity
                    if recovered + used_recoveries[recovery.id] > -number(recovery.quantity):
                        raise ValidationError(_('The recovery exceeds the outstanding shortage.'))
                rate = Decimal(str(source.basis_box_factor)) / Decimal(str(source.basis_physical_per_box))
                total += quantity * rate
                allocations.append(dict(source_allocation=allocation_id, source_id=source.id,
                                        quantity=float(quantity), recovery_id=recovery.id,
                                        branch_movement=movement_id))
            if abs(total - (counted - expected)) > Decimal('0.000001'):
                raise ValidationError(_('The signed movements do not match the submitted count.'))
            validated.append(dict(source_line=line_id, product_id=product_id, price=float(price), expiry=expiry,
                                  expected=float(expected), counted=float(counted), allocations=allocations))
        with self.env.cr.savepoint():
            received = receiver.create(dict(
                name=identity, replica_id=replica.id, db_serial=serial,
                source_document=self._positive_id(document['document']), source_session=self._positive_id(document['session']),
                store_id=selected.id, company_id=selected.sudo().sales_company_id.id,
                correction_id=correction.id, posted_at=posted_at, branch_actor=self._positive_id(document['actor']),
                fingerprint=fingerprint, envelope=document))
            for values in validated:
                allocations = values.pop('allocations')
                line = engine(self.env['ab_stocktaking_line']).create(dict(values, document_id=received.id))
                for values in allocations:
                    allocation = engine(self.env['ab_stocktaking_allocation']).create(dict(values, line_id=line.id))
                    movement = engine(self.env['ab_inventory'])._mirror_branch_movements(serial, [dict(
                        res_id=allocation.branch_movement, store_id=selected.id, source_id=allocation.source_id.id,
                        qty=allocation.quantity, model_ref='ab_inventory', header_ref=f'stocktaking/{identity}')])
                    engine(allocation).write(dict(movement_id=movement.id))
        return dict(identity=identity, state='received', fingerprint=fingerprint)


class Line(models.Model):
    _name = 'ab_stocktaking_line'
    _description = 'Received Stocktaking Group Count'
    _order = 'id'

    document_id = fields.Many2one('ab_stocktaking_document', required=True, readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one(related='document_id.store_id', store=True, index=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)
    source_line = fields.Integer(required=True, readonly=True)
    db_serial = fields.Integer(related='document_id.db_serial', store=True, index=True)
    product_id = fields.Many2one('ab_product', required=True, readonly=True, ondelete='restrict')
    price = fields.Float(string='Price', digits=(16, 6), required=True, readonly=True)
    expiry = fields.Date(string='Expiry', readonly=True)
    expected = fields.Float(string='Expected', digits=(16, 6), required=True, readonly=True)
    counted = fields.Float(string='Counted', digits=(16, 6), required=True, readonly=True)
    difference = fields.Float(string='Short / Over', digits=(16, 6), compute='_compute_difference')
    allocation_ids = fields.One2many('ab_stocktaking_allocation', 'line_id', string='Batch Allocations')

    _line_unique = models.Constraint('UNIQUE(document_id, source_line)', 'This Branch line already exists.')
    _origin_line_unique = models.Constraint('UNIQUE(db_serial, source_line)', 'This Branch line already exists.')

    @api.depends('counted', 'expected')
    def _compute_difference(self):
        for line in self:
            line.difference = line.counted - line.expected

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))


class Allocation(models.Model):
    _name = 'ab_stocktaking_allocation'
    _description = 'Received Stocktaking Batch Allocation'
    _order = 'id'

    line_id = fields.Many2one('ab_stocktaking_line', required=True, readonly=True, ondelete='restrict', index=True)
    store_id = fields.Many2one(related='line_id.store_id', store=True, index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True, index=True)
    source_allocation = fields.Integer(required=True, readonly=True)
    db_serial = fields.Integer(related='line_id.db_serial', store=True, index=True)
    branch_movement = fields.Integer(required=True, readonly=True)
    source_id = fields.Many2one('ab_product_source', required=True, readonly=True, ondelete='restrict')
    quantity = fields.Float(string='Signed Quantity', digits=(16, 6), required=True, readonly=True)
    recovery_id = fields.Many2one('ab_stocktaking_allocation', readonly=True, ondelete='restrict', index=True)
    recovery_ids = fields.One2many('ab_stocktaking_allocation', 'recovery_id', string='Recoveries')
    movement_id = fields.Many2one('ab_inventory', readonly=True, ondelete='restrict')

    _nonzero = models.Constraint('CHECK(quantity != 0)', 'An allocation must have a signed quantity.')
    _allocation_unique = models.Constraint('UNIQUE(line_id, source_allocation)', 'This Branch allocation already exists.')
    _origin_allocation_unique = models.Constraint('UNIQUE(db_serial, source_allocation)', 'This Branch allocation already exists.')
    _origin_movement_unique = models.Constraint('UNIQUE(db_serial, branch_movement)', 'This Branch allocation already exists.')

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))
