from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_transfer.models.workflow import _uuid


RECOUNT_PREFIX = 'batch-recount/'
_RECOUNT = object()


class Batch(models.Model):
    _inherit = 'ab_product_source'

    recount_request_ids = fields.One2many('ab_inventory_correction', 'source_id', readonly=True)
    revision_history = fields.Json(compute='_compute_recount_history', store=True, readonly=True, copy=False)

    @api.depends('recount_request_ids.recount_revision', 'recount_request_ids.line_ids.recount_receipt')
    def _compute_recount_history(self):
        for source in self:
            history, stores, store_versions = {}, {}, {}
            for request in source.sudo().recount_request_ids.sorted('id'):
                revision = request.recount_revision or {}
                if 'version' not in revision:
                    continue
                history.setdefault('1', revision['original'])
                history[str(revision['version'])] = {k: v for k, v in revision.items() if k != 'original'}
                for line in request.line_ids:
                    if (line.recount_receipt or {}).get('committed'):
                        stores[str(line.store_id.id)] = revision['version']
                        store_versions.setdefault(str(line.store_id.id), []).append(revision['version'])
            source.revision_history = dict(history, stores=stores, store_versions=store_versions) if history else False

    def _recount_history(self):
        self.ensure_one()
        return self.sudo().revision_history or {}

    @api.model_create_multi
    def create(self, vals_list):
        if any('revision_history' in vals for vals in vals_list):
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'revision_history' in vals:
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().write(vals)

    def _stock_batch_revision(self, store, version=None):
        self.ensure_one()
        history = self._recount_history()
        version = history.get('stores', {}).get(str(store.id), 1) if version is None else version
        if version == 1 and not history.get('1'):
            return super()._stock_batch_revision(store, version)
        values = history.get(str(version))
        if not values or version != 1 and version not in history.get('store_versions', {}).get(str(store.id), ()):
            raise ValidationError(_('The recorded batch revision is unavailable.'))
        return values


class Correction(models.Model):
    _inherit = 'ab_inventory_correction'

    correction_type = fields.Selection(
        [('hold', 'Hold and Replace'), ('recount', 'Correct Unit and Recount')],
        required=True, default='hold', copy=False,
    )
    recount_revision = fields.Json(readonly=True, copy=False)
    recount_product_category_id = fields.Many2one(
        related='source_id.product_id.uom_category_id', string='Current UoM Category',
    )
    recount_uom_category_id = fields.Many2one(
        'ab_product_uom_category', string='UoM Category',
        compute='_compute_recount_uom_category', inverse='_inverse_recount_uom_category',
    )
    recount_uom_id = fields.Many2one(
        'ab_product_uom', string='Correct Stock Unit', compute='_compute_recount_uom', inverse='_inverse_recount_uom',
    )
    recount_eligible_uom_ids = fields.Many2many('ab_product_uom', compute='_compute_recount_choices')
    recount_single_uom = fields.Boolean(compute='_compute_recount_choices')
    recount_uom_factor = fields.Float(related='recount_uom_id.factor', string='Unit Factor')
    recount_delta = fields.Float(string='Total Recount Adjustment', compute='_compute_recount_delta')

    @api.depends('recount_revision', 'recount_product_category_id')
    def _compute_recount_uom_category(self):
        units = self.env['ab_product_uom']
        for request in self:
            revision = request.recount_revision or {}
            unit = units.browse(revision.get('uom_id') or [])
            request.recount_uom_category_id = (
                revision.get('category_id') or unit.category_id or request.recount_product_category_id
            )

    def _recount_category_units(self, category):
        if not category.active:
            return self.env['ab_product_uom']
        return category.uom_ids.filtered(lambda unit: unit.active and isfinite(unit.factor) and unit.factor > 0)

    @api.depends('recount_uom_category_id.active', 'recount_uom_category_id.uom_ids.active',
                 'recount_uom_category_id.uom_ids.factor')
    def _compute_recount_choices(self):
        for request in self:
            units = request._recount_category_units(request.recount_uom_category_id)
            request.recount_eligible_uom_ids = units
            request.recount_single_uom = len(units) == 1

    @api.depends('recount_revision', 'state', 'recount_eligible_uom_ids', 'recount_single_uom')
    def _compute_recount_uom(self):
        units = self.env['ab_product_uom']
        for request in self:
            unit = units.browse((request.recount_revision or {}).get('uom_id') or [])
            if request.state == 'draft' and unit not in request.recount_eligible_uom_ids:
                unit = request.recount_eligible_uom_ids if request.recount_single_uom else units
            request.recount_uom_id = unit

    @api.onchange('source_id')
    def _onchange_recount_source(self):
        if self.correction_type == 'recount':
            self.recount_uom_category_id = self.recount_product_category_id
            self.recount_uom_id = self.recount_eligible_uom_ids if self.recount_single_uom else False

    @api.onchange('recount_uom_category_id')
    def _onchange_recount_uom_category(self):
        if self.recount_uom_id not in self.recount_eligible_uom_ids:
            self.recount_uom_id = self.recount_eligible_uom_ids if self.recount_single_uom else False

    def _inverse_recount_uom_category(self):
        self._check_manager_scope()
        units = self.env['ab_product_uom']
        for request in self:
            category = request.recount_uom_category_id
            candidates = request._recount_category_units(category)
            unit = units.browse((request.recount_revision or {}).get('uom_id') or [])
            if unit not in candidates:
                unit = candidates if len(candidates) == 1 else units
            request._set_draft_recount_unit(category, unit)

    def _inverse_recount_uom(self):
        self._check_manager_scope()
        for request in self:
            unit = request.recount_uom_id
            category = unit.category_id or request.recount_uom_category_id
            request._set_draft_recount_unit(category, unit)

    def _set_draft_recount_unit(self, category, unit):
        self.ensure_one()
        if self.state != 'draft':
            raise AccessError(_('Only draft corrections can be edited.'))
        if (category and not category.active) or (unit and unit not in self._recount_category_units(category)):
            raise ValidationError(_('Select an active unit in the selected unit category.'))
        self._set_request_workflow({'recount_revision': dict(
            self.recount_revision or {}, category_id=category.id or False, uom_id=unit.id or False,
        )})

    @api.depends('line_ids.recount_delta')
    def _compute_recount_delta(self):
        for request in self:
            request.recount_delta = sum(request.line_ids.mapped('recount_delta'))

    @api.model_create_multi
    def create(self, vals_list):
        if any('recount_revision' in vals for vals in vals_list):
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().create(vals_list)

    def _draft_correction_fields(self):
        return super()._draft_correction_fields() | {'recount_uom_category_id', 'recount_uom_id', 'correction_type'}

    def _recount_stock(self, stores=None):
        self.ensure_one()
        domain = fields.Domain('source_id', '=', self.source_id.id)
        if stores is not None:
            domain &= fields.Domain('store_id', 'in', stores.ids)
        return self.env['ab_inventory'].sudo()._read_group(
            domain & fields.Domain('status', 'in', ('saved', 'pending_main', 'pending_store')),
            ['store_id', 'status'], ['qty:sum'],
        )

    def action_find_recount_stores(self):
        self.ensure_one()
        self._check_manager_scope()
        if self.state != 'draft' or self.correction_type != 'recount' or not self.source_id:
            raise ValidationError(_('Select the original batch on a draft recount correction.'))
        stores = self.env['ab_store'].browse([store.id for store, _status, qty in self._recount_stock() if qty])
        self._check_store_company(stores)
        if not stores:
            raise ValidationError(_('No affected stores were found for this batch.'))
        self.write({'line_ids': [fields.Command.create({'store_id': store.id})
                                 for store in stores - self.line_ids.store_id]})

    def _prepare_recount_revision(self):
        self.ensure_one()
        source = self.source_id.sudo()
        unit = self.recount_uom_id
        category = self.recount_uom_category_id
        if not unit or unit not in self._recount_category_units(category):
            raise ValidationError(_('Select an active unit in the selected unit category.'))
        if any(self.line_ids.mapped('in_transit_count')):
            raise ValidationError(_('Resolve in-transit stock for this batch before starting its recount.'))
        if any(status != 'saved' and qty for _store, status, qty in self._recount_stock()):
            raise ValidationError(_('Resolve pending stock for this batch before starting its recount.'))
        history = source._recount_history()
        original = history.get('1') or source._stock_batch_revision(self.line_ids.store_id[:1], 1)
        version = max((int(key) for key in history if key.isdecimal()), default=1) + 1
        references = {}
        reference_per_piece = unit.factor
        if category != source.product_id.uom_category_id:
            # The physical stock unit and the product's sales reference live in
            # different categories. One verified corrected piece corresponds to
            # one original sales package, not to the old number of ledger pieces.
            sales_unit = source.product_id.uom_id
            if (not sales_unit or not sales_unit.active or sales_unit != source.uom_id
                    or sales_unit.category_id != source.product_id.uom_category_id
                    or original['uom_id'] != sales_unit.id or original['unit_factor'] != sales_unit.factor):
                raise ValidationError(_(
                    'Cross-category recounts require the original batch unit to match the product’s active default sales unit.'))
            reference_per_piece = original['unit_factor']
            references = dict(category_id=category.id, sales_uom_id=sales_unit.id,
                              stock_reference_per_piece=unit.factor)
        return dict(original, version=version, uom_id=unit.id,
                    unit=unit.with_context(lang='en_US').name, unit_factor=unit.factor,
                    reference_per_piece=reference_per_piece, reference_price=original['price'] / reference_per_piece,
                    original=original, **references)

    def _prepare_hold(self):
        result = super()._prepare_hold()
        if self.correction_type == 'recount':
            self.source_id.sudo().lock_for_update(allow_referencing=True)
            self.source_id.invalidate_recordset()
            open_recounts = self.sudo().search_count([
                ('source_id', '=', self.source_id.id), ('id', '!=', self.id), ('state', '=', 'active'),
                ('correction_type', '=', 'recount'), ('line_ids.closed', '=', False),
            ], limit=1)
            if open_recounts:
                raise ValidationError(_('This batch already has an unfinished recount correction.'))
            if any(qty and store not in self.line_ids.store_id for store, _status, qty in self._recount_stock()):
                raise ValidationError(_('Find all affected stores before requesting the hold.'))
            self._set_request_workflow({'recount_revision': self._prepare_recount_revision()})
        return result

    def action_withdraw_hold(self):
        self._check_manager_scope()
        if any(line.recount_receipt for line in self.line_ids):
            raise ValidationError(_('A staged recount must be resolved before withdrawing the hold.'))
        return super().action_withdraw_hold()


class CorrectionStore(models.Model):
    _inherit = 'ab_inventory_correction_line'

    recount_receipt = fields.Json(readonly=True, copy=False)
    recount_delta = fields.Float(string='Recount Adjustment', compute='_compute_recount_receipt')
    recount_balance = fields.Float(string='Recorded Stock', compute='_compute_recount_receipt')
    recount_status = fields.Char(string='Recount Status', compute='_compute_recount_receipt')

    @api.depends('recount_receipt', 'closed', 'decision')
    def _compute_recount_receipt(self):
        for line in self:
            details = line.recount_receipt or {}
            line.recount_delta = details.get('delta', 0)
            line.recount_balance = details.get('balance', 0)
            line.recount_status = (line.env._('Applied') if line.closed else
                                   line.env._('Awaiting Branch Acknowledgement') if details.get('committed') else
                                   line.env._('Ready to Receive') if details else
                                   line.env._('Awaiting Verified Count'))

    def _recount_line_balance(self):
        self.ensure_one()
        stock = self.correction_id._recount_stock(self.store_id)
        return stock_piece_quantity(round(sum(qty for _store, status, qty in stock if status == 'saved'), 6))

    def _recount_view(self):
        self.ensure_one()
        details = self.recount_receipt or {}
        request = self.correction_id
        revision = request.recount_revision or {}
        category = self.env['ab_product_uom_category'].browse(revision.get('category_id') or [])
        return dict(key=self.hold_key, version=self.version, batch=request.source_id.id,
                    product=request.source_id.product_id.code, reason=request.reason,
                    state=self.decision, acknowledged=self.delivered, ready=bool(details),
                    counted=self.counted_pieces, balance=details.get('balance'), delta=details.get('delta'),
                    unit=revision.get('unit', ''), category_id=category.id or False,
                    category=category.name or False)

    def _recount_validate_line(self, version):
        self.ensure_one()
        committed = self.closed and (self.recount_receipt or {}).get('hold_version') == version
        if (type(version) is not int or self.correction_id.correction_type != 'recount'
                or self.correction_id.state != 'active'
                or not committed and (not self.delivered or self.version != version)):
            raise ValidationError(_('Refresh the batch recount before continuing.'))

    def _require_recount_category(self, category_id):
        self.ensure_one()
        expected = (self.correction_id.recount_revision or {}).get('category_id')
        if expected and (type(category_id) is not int or category_id != expected):
            raise ValidationError(_('This recount needs a Branch version that supports the corrected unit category.'))

    def _hold_payload(self):
        result = super()._hold_payload()
        if self.correction_id.correction_type == 'recount':
            result['active'] = result['active'] and not self.closed
        return result


class CorrectionEvent(models.Model):
    _inherit = 'ab_inventory_correction_event'

    action = fields.Selection(selection_add=[
        ('recount_staged', 'Recount Staged'), ('recount_received', 'Recount Received at Central'),
        ('recount_applied', 'Recount Applied at Branch'),
    ], ondelete={key: 'cascade' for key in ('recount_staged', 'recount_received', 'recount_applied')})


class RecountReceiver(models.Model):
    _inherit = 'ab_sales_sync_request'

    def _recount_scope(self, serial, origin, store, key=None):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        lines = self._correction_lines(replica, selected).filtered(
            lambda line: line.correction_id.correction_type == 'recount' and (key is None or line.hold_key == key))
        if key is not None and len(lines) != 1:
            raise AccessError(_('This recount correction does not belong to the selected store.'))
        return selected, lines

    @api.model
    def inventory_management_recounts(self, serial, origin, store):
        _store, lines = self._recount_scope(serial, origin, store)
        lines = lines.filtered(lambda line: line.correction_id.state == 'active' and not line.closed)
        return {'store': store, 'rows': [line._recount_view() for line in lines]}

    @api.model
    def inventory_management_decide(self, serial, origin, store, key, version, quantity, reason, operator):
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        if self._correction_lines(replica, selected).filtered(
                lambda line: line.hold_key == key and line.correction_id.correction_type == 'recount'):
            raise ValidationError(_('Use the recount correction action for this batch.'))
        return super().inventory_management_decide(serial, origin, store, key, version, quantity, reason, operator)

    def _recount_pending_move(self, line):
        details = line.recount_receipt
        move = self._transfer_engine('ab_inventory').browse(details['movement']).exists()
        if not details['delta']:
            if move:
                raise ValidationError(_('The recount movement does not match the approved adjustment.'))
            return move
        if (len(move) != 1 or move.store_id != line.store_id or move.source_id != line.correction_id.source_id
                or move.header_ref != RECOUNT_PREFIX + line.hold_key or move.status != 'pending_store'
                or move.qty != details['delta']):
            raise ValidationError(_('The recount movement does not match the approved adjustment.'))
        return move

    @api.model
    def inventory_management_recount_count(self, serial, origin, store, key, version, balance, counted, operator,
                                           category_id=None):
        key = _uuid(key)
        selected, line = self._recount_scope(serial, origin, store, key)
        if (type(version) is not int or type(counted) is not int or not 0 <= counted < 2**31
                or not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512):
            raise ValidationError(_('Enter a non-negative whole physical count.'))
        try:
            balance = stock_piece_quantity(balance)
        except ValueError:
            raise ValidationError(_('The store balance cannot be verified.')) from None
        self._transfer_lock(selected)
        line.invalidate_recordset()
        line._recount_validate_line(version)
        line._require_recount_category(category_id)
        if line.recount_receipt:
            if line.counted_pieces == counted and line.recount_receipt['balance'] == stock_piece_payload(balance):
                return line._recount_view()
            raise ValidationError(_('A different recount adjustment is already staged.'))
        if line.decision != 'awaiting':
            raise ValidationError(_('Wait for Central to request a new recount.'))
        delta = counted - balance
        if balance != line._recount_line_balance() or delta > 0 or line.in_transit_count:
            line._set_workflow({'decision': 'disputed', 'counted_pieces': counted,
                                'discrepancy': _('The store balance differs or needs a positive adjustment. Review before receiving.')})
            line._record_event('disputed', operator.strip(), counted)
            return line._recount_view()
        source = line.correction_id.source_id
        move = self.env['ab_inventory']
        if delta:
            ref = RECOUNT_PREFIX + key
            header = self._transfer_engine('ab_inventory_header').create(dict(
                header_ref=ref, store_id=selected.id, to_store_id=selected.id, model_ref=line._name, res_id=line.id))
            move = self._transfer_engine('ab_inventory').with_context(_batch_recount=_RECOUNT).create(dict(
                header_id=header.id, header_ref=ref, store_id=selected.id,
                source_id=source.id, res_id=line.id, qty=stock_piece_payload(delta), status='pending_store'))
        line._set_workflow({'decision': 'approved', 'counted_pieces': counted,
                            'recount_receipt': dict(balance=stock_piece_payload(balance), delta=stock_piece_payload(delta),
                                                    hold_version=version,
                                                    movement=move.id or False, committed=False)})
        line._log_stock_event('recount_staged', stock_piece_payload(delta), move, operator.strip())
        return line._recount_view()

    def _recount_offer(self, line, version):
        line._recount_validate_line(version)
        details = line.recount_receipt
        if not details:
            raise ValidationError(_('The store recount has not been staged.'))
        source = line.correction_id.source_id
        revision = dict(line.correction_id.recount_revision)
        original = revision.pop('original')
        return dict(store=line.store_id.code, key=line.hold_key, version=version, batch=source.id,
                    product_id=source.product_id.id, balance=details['balance'], delta=details['delta'],
                    movement=details['movement'], original=original, revision=revision)

    @api.model
    def inventory_management_recount_snapshot(self, serial, origin, store, key, version):
        _store, line = self._recount_scope(serial, origin, store, _uuid(key))
        return self._recount_offer(line, version)

    @api.model
    def inventory_management_receive_recount(self, serial, origin, store, key, version, operator, category_id=None):
        key = _uuid(key)
        selected, line = self._recount_scope(serial, origin, store, key)
        if not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512:
            raise ValidationError(_('The receiving employee is required.'))
        self._transfer_lock(selected)
        line.invalidate_recordset()
        offer = self._recount_offer(line, version)
        line._require_recount_category(category_id)
        if not line.recount_receipt['committed']:
            if line._recount_line_balance() != stock_piece_quantity(offer['balance']):
                raise ValidationError(_('Stock changed after the recount. Review before receiving.'))
            move = self._recount_pending_move(line)
            move.sudo().with_context(_batch_recount=_RECOUNT).write({'status': 'saved'})
            line._set_workflow({'recount_receipt': dict(line.recount_receipt, committed=True)})
            line._log_stock_event('recount_received', offer['delta'], move, operator.strip())
        return dict(offer, state='received')

    @api.model
    def inventory_management_recount_applied(self, serial, origin, store, key, version):
        key = _uuid(key)
        selected, line = self._recount_scope(serial, origin, store, key)
        self._transfer_lock(selected)
        line.invalidate_recordset()
        offer = self._recount_offer(line, version)
        if not line.recount_receipt['committed']:
            raise ValidationError(_('The recount has not been received at Central.'))
        if not line.closed:
            line._set_workflow({'closed': True, 'version': line.version + 1})
            line._record_event('recount_applied', self.env.user.display_name, offer['delta'])
        return {'store': store, 'key': key, 'state': 'applied'}


class RecountMovement(models.Model):
    _inherit = 'ab_inventory'

    @api.model_create_multi
    def create(self, vals_list):
        if (any((vals.get('header_ref') or '').startswith(RECOUNT_PREFIX) for vals in vals_list)
                and self.env.context.get('_batch_recount') is not _RECOUNT):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
        notice_sources = self.env['ab_product_source'].browse({
            vals['source_id'] for vals in vals_list if vals.get('source_id') and vals.get('qty')
            and vals.get('model_ref') == 'ab_purchase_notice_line'
        })
        for source in notice_sources:
            history = source._recount_history()
            if any(history[str(version)].get('stock_reference_per_piece')
                   for version in history.get('stores', {}).values()):
                raise ValidationError(_('Stock notices for a batch recounted in another unit category require review.'))
        return super().create(vals_list)

    def write(self, vals):
        if (self.filtered(lambda move: (move.header_ref or '').startswith(RECOUNT_PREFIX))
                and self.env.context.get('_batch_recount') is not _RECOUNT):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _keep_recount_moves(self):
        if self.filtered(lambda move: (move.header_ref or '').startswith(RECOUNT_PREFIX)):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
