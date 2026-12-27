from fractions import Fraction
from math import isfinite
from uuid import uuid4

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_inventory.models.ab_product_source_inherit import AbProductSource as PostedBatchGuard
from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_product_source.models.ab_product_inherit import AbProduct as ProductSourceGuard
from odoo.addons.ab_transfer.models.workflow import _uuid

from .stock import RECOUNT_ENGINE, RECOUNT_PREFIX


NEW_TYPES = ('price', 'unit')
FEATURE_PARAMETER = 'ab_inventory_management.correction_submission'
MODERATOR = 'ab_inventory_management.group_inventory_management_moderator'
MANAGER = 'ab_inventory_management.group_inventory_management_manager'


class CorrectionSubmission(models.Model):
    _inherit = 'ab_inventory_correction'

    state = fields.Selection(selection_add=[('approval', 'Manager Approval'), ('active',), ('done', 'Completed')],
                             ondelete={'approval': 'set default', 'done': 'set default'})
    correction_type = fields.Selection(selection_add=[('price', 'Correct Price'), ('unit', 'Correct Unit and Recount')],
                                       default='price', ondelete={'price': 'set default', 'unit': 'set default'})
    new_type = fields.Selection([
        ('price', 'Correct Price'),
        ('unit', 'Correct Unit and Recount'),
        ('batch_unit', 'Correct Batch Unit Only'),
    ], string='Correction Type', compute='_compute_new_type', inverse='_inverse_new_type')
    batch_number = fields.Integer(string='Batch ID', compute='_compute_batch_number', inverse='_inverse_batch_number')
    batch_label = fields.Char(string='Batch', compute='_compute_batch_number')
    selling_price = fields.Float(string='Corrected Selling Price', digits=(16, 3))
    product_category = fields.Many2one('ab_product_uom_category', string='Corrected Unit Category')
    sales_unit = fields.Many2one('ab_product_uom', string='Default Sales Unit')
    purchase_unit = fields.Many2one('ab_product_uom', string='Default Purchase Unit')
    stock_unit = fields.Many2one('ab_product_uom', string='Correct Stock Unit')
    reference_unit = fields.Many2one('ab_product_uom', string='Verified Reference Unit')
    reviewed_units = fields.Boolean(string='Reviewed Other Batches and In-Flight Receipts')
    stock_snapshot = fields.Json(readonly=True, copy=False)
    approved_by = fields.Many2one('res.users', readonly=True, copy=False)

    @api.depends('correction_type', 'recount_revision')
    def _compute_new_type(self):
        for request in self:
            request.new_type = (request._submission_kind() if request.correction_type in NEW_TYPES else False)

    def _inverse_new_type(self):
        # The public create/write entry points normalize the selection and protect workflow metadata.
        pass

    def _submission_kind(self):
        self.ensure_one()
        if self.correction_type == 'unit' and (self.recount_revision or {}).get('batch_only'):
            return 'batch_unit'
        return self.correction_type

    @api.depends('source_id')
    def _compute_batch_number(self):
        for request in self:
            batch = request.sudo().source_id
            request.batch_number = batch.id
            request.batch_label = batch.display_name

    def _inverse_batch_number(self):
        # Normalize the input before create/write, where company and draft state are checked.
        pass

    @api.model
    def _submission_replicas(self):
        configured = self.env['ir.config_parameter'].sudo().get_param(FEATURE_PARAMETER, '')
        return {int(value) for value in configured.split(',') if value.isdecimal()}

    @api.model
    def _new_batch(self, number, company):
        if (not self.env.user.has_group(MODERATOR) or company not in self.env.companies
                or type(number) is not int or number <= 0):
            raise AccessError(_('Select a batch in the correction company.'))
        inventory = self.env['ab_inventory'].sudo()
        move = inventory.search([
            ('source_id', '=', number), ('store_id.sales_company_id', '=', company.id),
            ('status', 'in', ('saved', 'pending_main', 'pending_store')),
        ], limit=1)
        if not move:
            raise AccessError(_('Select a batch in the correction company.'))
        return move.source_id

    @api.model
    @api.readonly
    def search_correction_batches(self, term):
        if not self.env.user.has_group(MODERATOR):
            raise AccessError(_('Inventory Management access is required.'))
        if not isinstance(term, str) or len(term) > 120:
            return []
        term = term.strip()
        if not term:
            return []
        if ',' in term and term.replace(',', '').isascii() and term.replace(',', '').isdecimal():
            term = term.replace(',', '')
        domain = [('inventory_correction_move_ids', 'any', [
            ('store_id.sales_company_id', '=', self.env.company.id),
            ('status', 'in', ('saved', 'pending_main', 'pending_store')),
        ])]
        matches = self.env['ab_product_source'].sudo().name_search(term, domain=domain, limit=15)
        return [dict(id=number, label=label) for number, label in matches]

    @api.model
    @api.readonly
    def preview_correction(self, number, include_impact=False, request_id=False):
        company = self.env.company
        if request_id:
            request = self.browse(request_id).exists()
            request.ensure_one()
            request._check_correction_scope()
            company = request.company_id
        source = self._new_batch(number, company)
        draft = self.sudo().new({'source_id': source.id, 'company_id': company.id})
        moves = draft._workflow_stock()
        draft._check_store_company(moves.store_id)
        labels = {'saved': _('Saved'), 'pending_main': _('Pending Main'), 'pending_store': _('Pending Store')}
        rows = [
            dict(id=store.id, name=store.display_name,
                 status=' / '.join(label for key, label in labels.items() if key in stock.mapped('status')))
            for store, stock in moves.grouped('store_id').items()
        ]
        result = dict(stores=rows)
        if include_impact is True:
            result['impact'] = self.with_company(company)._product_stock_impact(source)
        return result

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        batch_only = []
        for inputs in vals_list:
            vals = dict(inputs)
            kind = vals.pop('new_type', None) or vals.get('correction_type', 'price')
            if kind not in (*NEW_TYPES, 'batch_unit'):
                raise ValidationError(_('Select a current correction type.'))
            if set(vals) - self._draft_correction_fields() - {'batch_number'}:
                raise AccessError(_('Only the correction workflow can set request progress.'))
            company = self.env['res.company'].browse(vals.get('company_id', self.env.company.id))
            batch = self._new_batch(vals.pop('batch_number', None) or vals.get('source_id'), company)
            batch_only.append(kind == 'batch_unit')
            prepared.append(dict(vals, source_id=batch.id, company_id=company.id,
                                 correction_type='unit' if kind == 'batch_unit' else kind,
                                 stock_snapshot=False, approved_by=False))
        context = {key: value for key, value in self.env.context.items() if key != 'default_recount_revision'}
        requests = super(CorrectionSubmission, self.with_context(context)).create(prepared)
        for request, only in zip(requests, batch_only):
            if only:
                request._set_request_workflow({'recount_revision': {'batch_only': True}})
            if not request.line_ids:
                request.action_find_affected_branches()
        return requests

    def write(self, vals):
        vals = dict(vals)
        kind = vals.pop('new_type', None)
        if kind is not None:
            vals['correction_type'] = 'unit' if kind == 'batch_unit' else kind
        if ('correction_type' in vals
                and (vals['correction_type'] not in NEW_TYPES or any(
                    request.correction_type not in NEW_TYPES for request in self))):
            raise AccessError(_('The original correction workflow is preserved for this request.'))
        if 'batch_number' in vals:
            vals['source_id'] = vals.pop('batch_number')
        if {'source_id', 'company_id'} & vals.keys() and any(r.correction_type in NEW_TYPES for r in self):
            for request in self:
                company = self.env['res.company'].browse(vals.get('company_id', request.company_id.id))
                self._new_batch(vals.get('source_id', request.sudo().source_id.id), company)
        result = super().write(vals)
        if {'source_id', 'company_id', 'correction_type'} & vals.keys():
            current = self.filtered(lambda request: request.correction_type in NEW_TYPES)
            for request in current:
                values = {'stock_snapshot': False}
                if kind is not None:
                    values['recount_revision'] = {'batch_only': True} if kind == 'batch_unit' else False
                request._set_request_workflow(values)
                if {'source_id', 'company_id'} & vals.keys():
                    request.action_find_affected_branches()
        return result

    def _draft_correction_fields(self):
        return super()._draft_correction_fields() | {
            'selling_price', 'product_category', 'sales_unit', 'purchase_unit', 'stock_unit',
            'reference_unit', 'reviewed_units',
        }

    def _check_correction_scope(self):
        legacy = self.filtered(lambda request: request.correction_type not in NEW_TYPES)
        if legacy:
            legacy._check_manager_scope()
        current = self - legacy
        if not current:
            return
        current.check_access('read')
        if not self.env.user.has_group(MODERATOR):
            raise AccessError(_('Inventory Management access is required.'))
        for request in current:
            request._new_batch(request.sudo().source_id.id, request.company_id)
            request._check_store_company(request.line_ids.store_id)

    def _workflow_stock(self):
        self.ensure_one()
        return self._recount_movements().filtered(
            lambda move: move.status == 'saved' or not (move.header_ref or '').startswith(RECOUNT_PREFIX))

    def _stock_stamp(self, movements):
        return [[move.id, move.store_id.id, move.status, stock_piece_payload(stock_piece_quantity(move.qty))]
                for move in movements.sorted('id')]

    def action_find_affected_branches(self):
        self.ensure_one()
        self._check_correction_scope()
        self.lock_for_update()
        self.invalidate_recordset()
        if self.state != 'draft' or self.correction_type not in NEW_TYPES:
            raise ValidationError(_('Find affected branches on a draft correction.'))
        moves = self._workflow_stock()
        stores = moves.store_id
        self._check_store_company(stores)
        if not stores:
            raise ValidationError(_('No affected stores were found for this batch.'))
        new_lines = [Command.create({'store_id': store.id}) for store in stores - self.line_ids.store_id]
        self.line_ids.filtered(lambda line: line.store_id not in stores).sudo().unlink()
        if self.stock_snapshot != self._stock_stamp(moves):
            self.line_ids._set_workflow({'counts_confirmed': False})
        self.write({'line_ids': new_lines})
        self._set_request_workflow({'stock_snapshot': self._stock_stamp(moves)})

    def action_request_hold(self):
        self.ensure_one()
        if self.correction_type not in NEW_TYPES:
            return super().action_request_hold()
        self._check_correction_scope()
        self.lock_for_update()
        self.invalidate_recordset()
        if not self._submission_replicas():
            raise ValidationError(_('Correction submission is unavailable during the upgrade.'))
        if self.state not in ('draft', 'approval') or not (self.reason or '').strip():
            raise ValidationError(_('Enter a reason on a draft correction.'))
        manager = self.env.user.has_group(MANAGER)
        if self.state == 'approval' and not manager:
            raise AccessError(_('Only a manager can approve a unit correction.'))
        self._check_submission_stock()
        if (manager and self._submission_kind() == 'unit'
                and self.env.context.get('inventory_confirm_product_effect') is not True):
            raise ValidationError(_('Confirm the product-wide impact warning before submitting.'))
        if self.correction_type == 'unit' and not manager:
            self._product_values()
            self._set_request_workflow({'state': 'approval', 'requested_by': self.env.uid})
            return
        self._submit_correction()

    def action_return_to_draft(self):
        self.ensure_one()
        self._check_correction_scope()
        self.lock_for_update()
        self.invalidate_recordset()
        if self.state != 'approval' or not self.env.user.has_group(MANAGER):
            raise AccessError(_('Only a manager can return a unit correction to draft.'))
        self._set_request_workflow({'state': 'draft', 'requested_by': False})

    def action_withdraw_hold(self):
        if any(request.correction_type in NEW_TYPES for request in self):
            raise ValidationError(_('A submitted correction must be resolved through the correction workflow.'))
        return super().action_withdraw_hold()

    def _check_submission_stock(self):
        self.ensure_one()
        moves = self._workflow_stock()
        self._check_store_company(moves.store_id)
        if (not moves or set(moves.store_id.ids) != set(self.line_ids.store_id.ids)
                or self.stock_snapshot != self._stock_stamp(moves)):
            raise ValidationError(_('Stock changed. Find affected branches and review the quantities again.'))
        return moves

    @api.onchange('recount_uom_category_id', 'product_category')
    def _onchange_recount_uom_category(self):
        if self.new_type not in ('unit', 'batch_unit'):
            return super()._onchange_recount_uom_category()
        eligible = self._recount_category_units(self.product_category)
        for field in ('sales_unit', 'purchase_unit', 'stock_unit', 'reference_unit'):
            if self[field] and self[field] not in eligible:
                self[field] = False

    def _product_values(self):
        self.ensure_one()
        category = self.product_category
        eligible = self._recount_category_units(category)
        if self._submission_kind() == 'batch_unit':
            if not category or self.stock_unit not in eligible:
                raise ValidationError(_('Select an active stock unit in the corrected category.'))
            return {}
        if not category or any(unit not in eligible for unit in (self.sales_unit, self.purchase_unit, self.stock_unit)):
            raise ValidationError(_('Select active sales, purchase and stock units in the corrected category.'))
        result = dict(uom_category_id=category.id, uom_id=self.sales_unit.id, uom_pur_id=self.purchase_unit.id)
        if self.reference_unit:
            if self.reference_unit not in eligible or self.reference_unit.factor != 1:
                raise ValidationError(_('The verified reference unit must be active and have a factor of one.'))
            package = Fraction(str(self.sales_unit.factor))
            if package.denominator != 1 or not 0 < package < 2**31:
                raise ValidationError(_('The verified sales package must contain a whole number of reference units.'))
            result.update(u_s_num=int(package), u_s_name=self.reference_unit.with_context(lang='en_US').name)
        return result

    def _product_stock_impact(self, source):
        product = source.product_id
        groups = self.env['ab_inventory'].sudo()._read_group([
            ('source_id.product_id', '=', product.id), ('source_id', '!=', source.id),
            ('store_id.sales_company_id', '=', self.env.company.id),
            ('status', 'in', ('saved', 'pending_main', 'pending_store')),
        ], ['source_id', 'store_id', 'status'], ['qty:sum'])
        saved = set()
        pending = set()
        stores = set()
        for batch, store, status, qty in groups:
            if qty:
                (saved if status == 'saved' else pending).add(batch.id)
                stores.add(store.id)
        return dict(saved=len(saved), pending=len(pending), stores=len(stores),
                    category=product.uom_category_id.display_name, sales_unit=product.uom_id.display_name)

    def _submit_correction(self):
        self.ensure_one()
        receiver = self.env['ab_sales_sync_request']
        receiver._transfer_lock(self.line_ids.store_id)
        source = self.sudo().with_context({}).source_id
        source.product_id.lock_for_update(allow_referencing=True)
        source.lock_for_update(allow_referencing=True)
        source.invalidate_recordset()
        moves = self._check_submission_stock()
        batch_only = self._submission_kind() == 'batch_unit'
        open_requests = self.sudo().search([
            ('id', '!=', self.id), ('state', '=', 'active'),
            ('source_id.product_id', '=', source.product_id.id), ('line_ids.closed', '=', False),
        ])
        if any(not batch_only or request.source_id == source or request._submission_kind() == 'unit'
               for request in open_requests):
            raise ValidationError(_('Resolve the active correction for this product first.'))
        linked = self.env['ab_inventory_correction_line'].sudo().search([
            ('correction_id.source_id', '=', source.id), ('submission_status', '!=', False),
        ])
        pending_ids = set(str(move.id) for move in moves if move.status != 'saved')
        if any(pending_ids.intersection((line.recount_receipt or {}).get('pending', {})) for line in linked):
            raise ValidationError(_('Receive the stock covered by the earlier correction before submitting another.'))
        original = source._stock_batch_revision(self.line_ids.store_id[:1], 1)
        history = source._recount_history()
        version = max((int(key) for key in history if key.isdecimal()), default=1) + 1
        data_by_store = moves.grouped('store_id')
        unit_change = self.correction_type == 'unit'
        product_values = self._product_values() if unit_change else {}
        if unit_change:
            if source.product_id.uom_id.factor <= 0:
                raise ValidationError(_('The existing sales unit has no valid conversion.'))
        else:
            if not isfinite(self.selling_price) or not 0 < self.selling_price < 10**12:
                raise ValidationError(_('Enter a valid corrected selling price.'))
        before = {line.store_id.id: source._stock_batch_revision(line.store_id) for line in self.line_ids}
        sale_unit = source.product_id.uom_id
        if batch_only and any(
            terms['uom_id'] != sale_unit.id and not terms.get('batch_only')
            for terms in before.values()
        ):
            raise ValidationError(_('The existing batch unit must match its current selling package before a batch-only correction.'))
        if not unit_change and len({(terms['uom_id'], terms['unit_factor'],
                                     terms['reference_per_piece']) for terms in before.values()}) != 1:
            raise ValidationError(_('Reconcile the batch revisions across affected stores before correcting its price.'))
        plans = []
        supported_replicas = self._submission_replicas()
        for line in self.line_ids.sudo():
            store = line.store_id
            replica = receiver._transfer_enrollments(store)
            if len(replica) != 1 or not (store.active and store.allow_sale and store.allow_transfer):
                raise ValidationError(_('Every affected store needs one enrolled transfer replica.'))
            if replica.id not in supported_replicas:
                raise ValidationError(_('Upgrade correction support on every affected Branch before submitting.'))
            plan = line._plan_submission(data_by_store[store], before[store.id])
            plans.append((line, replica, plan))

        if product_values:
            # The approved product-wide workflow is the only path through the sourced-product guard.
            super(ProductSourceGuard, source.product_id).write(product_values)
        if not unit_change:
            super(PostedBatchGuard, source).write({'price': self.selling_price})

        # Keep the original version readable before any current values can be used for historical sales.
        factor = self.stock_unit.factor if unit_change else original['unit_factor']
        base = before[self.line_ids[0].store_id.id]
        price_factor = base['reference_per_piece'] if base.get('stock_reference_per_piece') else base['unit_factor']
        terms = dict(base, original=original, version=version, price=source.price,
                     reference_price=source.price / price_factor)
        if unit_change:
            label = self.stock_unit.with_context(lang='en_US').name
            if batch_only:
                label = f"{label} ({self.product_category.with_context(lang='en_US').name})"
            terms.update(uom_id=self.stock_unit.id, unit=label, unit_factor=factor,
                         category_id=self.product_category.id)
            if batch_only:
                # The POS uses the catalog sales factor for billing. One recounted piece is one
                # intact selling package for this batch, with its own physical package factor.
                terms.update(batch_only=True, reference_per_piece=sale_unit.factor,
                             stock_reference_per_piece=factor, sales_uom_id=sale_unit.id,
                             corrected_sale_unit_id=sale_unit.id, reference_price=source.price / sale_unit.factor)
            else:
                terms.update(reference_per_piece=factor, corrected_sale_unit_id=self.sales_unit.id,
                             reference_price=source.price / factor)
                for key in ('batch_only', 'stock_reference_per_piece', 'sales_uom_id'):
                    terms.pop(key, None)
        self._set_request_workflow(dict(recount_revision=terms, state='active',
                                        requested_by=self.requested_by.id or self.env.uid,
                                        approved_by=self.env.uid if unit_change else False))
        for line, replica, plan in plans:
            line._stage_submission(replica, plan, before[line.store_id.id], product_values)
        self._finish_submission()

    def _finish_submission(self):
        self.ensure_one()
        if self.state == 'active' and all(self.sudo().line_ids.mapped('closed')):
            self._set_request_workflow({'state': 'done'})


class CorrectionSubmissionLine(models.Model):
    _name = 'ab_inventory_correction_line'
    _inherit = ['ab_inventory_correction_line', 'mail.thread']

    saved_count = fields.Integer(string='Corrected Saved Quantity')
    pending_count = fields.Integer(string='Corrected Pending Quantity')
    counts_confirmed = fields.Boolean(string='Verified Quantities')
    stock_stage = fields.Char(string='Stock Status', compute='_compute_stock_stage')
    submission_status = fields.Selection([
        ('pending', 'Central Applied'), ('awaiting', 'Awaiting Branch'), ('applied', 'Applied'),
    ], readonly=True, copy=False)

    @api.depends('correction_id.stock_snapshot', 'store_id')
    def _compute_stock_stage(self):
        labels = {'saved': _('Saved'), 'pending_main': _('Pending Main'), 'pending_store': _('Pending Store')}
        for line in self:
            stages = {row[2] for row in line.correction_id.stock_snapshot or [] if row[1] == line.store_id.id}
            line.stock_stage = ' / '.join(label for state, label in labels.items() if state in stages)

    def write(self, vals):
        draft_counts = {'saved_count', 'pending_count', 'counts_confirmed'}
        if not vals or set(vals) - draft_counts:
            return super().write(vals)
        self.check_access('write')
        requests = self.correction_id
        requests._check_correction_scope()
        requests.lock_for_update()
        requests.invalidate_recordset(['state', 'correction_type'])
        if any(line.correction_id.state != 'draft' or line.correction_id.correction_type != 'unit' for line in self):
            raise AccessError(_('Edit quantities on a draft unit correction.'))
        return self._set_workflow(vals)

    def _plan_submission(self, moves, before):
        self.ensure_one()
        saved = moves.filtered(lambda move: move.status == 'saved')
        pending = (moves - saved).filtered('qty')
        balance = stock_piece_quantity(round(sum(saved.mapped('qty')), 6))
        if self.correction_id.correction_type == 'price':
            return dict(saved=bool(saved), balance=stock_piece_payload(balance), delta=0, pending={})
        if (not self.counts_confirmed or not 0 <= self.saved_count < 2**31 or not 0 <= self.pending_count < 2**31
                or not saved and self.saved_count or not pending and self.pending_count
                or balance < 0 or any(move.qty < 0 or not move._batch_fix_receipt() for move in pending)):
            raise ValidationError(_('Verify the saved and pending quantities and resolve any ambiguous receipts.'))
        request = self.correction_id
        product = request.source_id.product_id
        previous_rate = Fraction(str(before['reference_per_piece']))
        if request._submission_kind() == 'batch_unit':
            ratio = previous_rate / Fraction(str(product.uom_id.factor))
        else:
            ratio = previous_rate / Fraction(str(request.stock_unit.factor))
            if product.uom_category_id != request.product_category:
                ratio *= Fraction(str(request.sales_unit.factor)) / Fraction(str(product.uom_id.factor))
        entries = {}
        for move in pending:
            original = stock_piece_quantity(move.qty)
            corrected = Fraction(self.pending_count) if len(pending) == 1 else Fraction(original) * ratio
            if corrected.denominator != 1 or not 0 <= corrected < 2**31:
                raise ValidationError(_('Resolve pending receipts that cannot be converted into whole quantities.'))
            entries[str(move.id)] = dict(before=stock_piece_payload(original), after=int(corrected))
        if sum(entry['after'] for entry in entries.values()) != self.pending_count:
            raise ValidationError(_('The corrected pending quantity must match the verified receipt split.'))
        return dict(saved=bool(saved), balance=stock_piece_payload(balance),
                    delta=stock_piece_payload(self.saved_count - balance) if saved else 0, pending=entries)

    def _stage_submission(self, replica, plan, before, product):
        self.ensure_one()
        key = str(uuid4())
        self._set_workflow(dict(replica_id=replica.id, hold_key=key, version=1))
        for origin, item in plan['pending'].items():
            delta = stock_piece_quantity(item['after']) - stock_piece_quantity(item['before'])
            if delta:
                item['staged'] = self._create_recount_move(delta, 'pending_store', int(origin)).id
        adjustment = self._create_recount_move(plan['delta'], 'pending_store') if plan['delta'] else False
        waiting = plan['saved']
        self._set_workflow(dict(
            submission_status='awaiting' if waiting else 'pending', closed=not waiting,
            recount_receipt=dict(plan, movement=adjustment.id if adjustment else False, before=before,
                                 product=product, pre_receipt=not waiting, committed=not waiting),
        ))
        self._record_event('requested', self.env.user.display_name)
        if waiting:
            self.message_post(body=_('Correction submitted. Awaiting Branch application.'), subtype_xmlid='mail.mt_note')

    def _hold_payload(self):
        result = super()._hold_payload()
        if self.submission_status:
            result.update(active=not self.closed, correction=True)
        return result

    def _submission_offer(self):
        self.ensure_one()
        data = self.recount_receipt
        request = self.correction_id
        source = request.source_id
        revision = dict(request.recount_revision)
        original = revision.pop('original')
        return dict(key=self.hold_key, version=1, kind=request._submission_kind(), batch=source.id,
                    product_id=source.product_id.id, product=source.product_id.code,
                    reason=request.reason, state=self.submission_status, before=data['before'],
                    original=original, revision=revision, product_values=data['product'], balance=data['balance'],
                    delta=data['delta'], movement=data['movement'])


class CorrectionSubmissionReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def inventory_management_requests(self, serial, origin, store):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        rows = self._correction_lines(replica, selected).filtered(
            lambda line: line.submission_status in ('awaiting', 'applied'))
        return dict(store=store, enabled=bool(rows) or replica.id in self.env['ab_inventory_correction']._submission_replicas(),
                    rows=[line._submission_offer() for line in rows])

    def _submission_line(self, serial, origin, store, key, version):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        key = _uuid(key)
        if type(version) is not int or version != 1:
            raise ValidationError(_('Refresh the correction request.'))
        lines = self._correction_lines(replica, selected).filtered(
            lambda line: line.hold_key == key and line.submission_status in ('awaiting', 'applied'))
        if len(lines) != 1:
            raise AccessError(_('The correction request does not belong to this store.'))
        return selected, lines

    @api.model
    def inventory_management_apply_snapshot(self, serial, origin, store, key, version, balance):
        selected, line = self._submission_line(serial, origin, store, key, version)
        self._transfer_lock(selected)
        line.invalidate_recordset()
        offer = line._submission_offer()
        if (line.submission_status == 'awaiting' and offer['kind'] in ('unit', 'batch_unit')
                and (stock_piece_quantity(balance) != stock_piece_quantity(offer['balance'])
                     or line._recount_line_balance() != stock_piece_quantity(offer['balance']))):
            raise ValidationError(_('Saved stock changed. Central must review the correction.'))
        return dict(offer, store=store)

    @api.model
    def inventory_management_request_applied(self, serial, origin, store, key, version, operator):
        selected, line = self._submission_line(serial, origin, store, key, version)
        if not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512:
            raise ValidationError(_('The applying employee is required.'))
        self._transfer_lock(selected)
        line.invalidate_recordset()
        if line.submission_status == 'awaiting':
            request = line.correction_id
            request.lock_for_update()
            line.invalidate_recordset()
            data = line.recount_receipt
            if request.correction_type == 'unit' and line._recount_line_balance() != stock_piece_quantity(data['balance']):
                raise ValidationError(_('Saved stock changed. Central must review the correction.'))
            move = self.env['ab_inventory'].sudo().browse(data['movement']).exists()
            if data['delta']:
                if (not move or move.store_id != selected or move.source_id != request.source_id
                        or move.status != 'pending_store' or move.header_ref != RECOUNT_PREFIX + line.hold_key
                        or stock_piece_quantity(move.qty) != stock_piece_quantity(data['delta'])):
                    raise ValidationError(_('The staged movement no longer matches the correction.'))
                move.with_context(_batch_recount=RECOUNT_ENGINE).write({'status': 'saved'})
            line._set_workflow(dict(submission_status='applied', closed=True, version=line.version + 1,
                                    recount_receipt=dict(data, committed=True)))
            line._record_event('recount_applied', operator.strip(), data['delta'])
            line.message_post(body=_('Applied at Branch by %s.', operator.strip()), subtype_xmlid='mail.mt_note')
            request._finish_submission()
        return dict(store=store, key=line.hold_key, state='applied')

    @api.model
    def inventory_management_decide(self, serial, origin, store, key, version, quantity, reason, operator):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if any(line.hold_key == key and line.submission_status for line in self._correction_lines(replica, selected)):
            raise ValidationError(_('Apply this request through Correction Requests.'))
        return super().inventory_management_decide(serial, origin, store, key, version, quantity, reason, operator)

    def _standalone_pending_selection(self, header, movements, store):
        selected = super()._standalone_pending_selection(header, movements, store)
        return selected.filtered(lambda move: not (move.header_ref or '').startswith(RECOUNT_PREFIX))

    def _pre_receipt_fixes(self, replica, store, batches):
        fixes = super()._pre_receipt_fixes(replica, store, batches)
        lines = self._correction_lines(replica, store).filtered(
            lambda line: line.submission_status in ('pending', 'applied') and line.correction_id.source_id.id in batches)
        for line in lines.sorted(lambda row: row.correction_id.recount_revision['version']):
            offer = line._submission_offer()
            fixes.append({field: offer[field] for field in (
                'batch', 'product_id', 'original', 'revision', 'product_values', 'kind',
            )})
        return fixes

    def _request_receipt_fixes(self, replica, store, result):
        batches = {row['batch'] for row in result.get('batches', [])}
        lines = self._correction_lines(replica, store).filtered(
            lambda line: line.submission_status in ('pending', 'applied')
            and line.correction_id.source_id.id in batches)
        latest = {}
        for line in lines.sorted(lambda row: row.correction_id.recount_revision['version']):
            offer = line._submission_offer()
            if offer['kind'] == 'unit':
                latest[offer['batch']] = {field: offer[field] for field in (
                    'batch', 'product_id', 'original', 'revision', 'product_values', 'kind',
                )}
        return dict(result, fixes=list(latest.values())) if latest else result

    @api.model
    @api.readonly
    def purchase_receipt_sources(self, serial, origin, store, receipt_key, revision):
        result = super().purchase_receipt_sources(serial, origin, store, receipt_key, revision)
        replica, selected, _purchases = self._purchase_store(serial, origin, store, write=True)
        return self._request_receipt_fixes(replica, selected, result)

    @api.model
    @api.readonly
    def standalone_pending_receipt_snapshot(self, serial, origin, store, header_id, revision, registration=False):
        result = super().standalone_pending_receipt_snapshot(serial, origin, store, header_id, revision,
                                                             registration=registration)
        replica, selected = self._standalone_pending_scope(serial, origin, store, header_id, revision)
        return self._request_receipt_fixes(replica, selected, result)

    @api.model
    @api.readonly
    def transfer_receipt_sources(self, serial, origin, store, key):
        result = super().transfer_receipt_sources(serial, origin, store, key)
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        fixes = [fix for fix in result.get('fixes', []) if 'product_values' not in fix]
        adjusted = self._request_receipt_fixes(replica, selected, dict(result, fixes=[]))
        return dict(result, fixes=fixes + adjusted['fixes'])


class CorrectionReceiptMovement(models.Model):
    _inherit = 'ab_inventory'

    def _post_receipt_batch_deltas(self):
        super()._post_receipt_batch_deltas()
        origins = {str(move.id): move for move in self}
        lines = self.env['ab_inventory_correction_line'].sudo().search([
            ('store_id', 'in', self.store_id.ids), ('correction_id.source_id', 'in', self.source_id.ids),
            ('submission_status', 'in', ('pending', 'applied')),
        ])
        for line in lines:
            data = line.recount_receipt
            pending = dict(data.get('pending', {}))
            modified = False
            for key in pending.keys() & origins.keys():
                entry = pending[key]
                if not entry.get('staged') or entry.get('adjustment'):
                    continue
                origin = origins[key]
                move = self.sudo().browse(entry['staged']).exists()
                delta = stock_piece_quantity(entry['after']) - stock_piece_quantity(entry['before'])
                if (not move or origin.qty != entry['before'] or move.status != 'pending_store'
                        or move.source_id != origin.source_id or move.store_id != origin.store_id
                        or stock_piece_quantity(move.qty) != delta):
                    raise ValidationError(_('The pending movement no longer matches the approved correction.'))
                move.with_context(_batch_recount=RECOUNT_ENGINE).write({'status': 'saved'})
                line._log_stock_event('recount_received', delta, move)
                pending[key] = dict(entry, adjustment=move.id)
                modified = True
            if modified:
                line._set_workflow({'recount_receipt': dict(data, pending=pending)})
