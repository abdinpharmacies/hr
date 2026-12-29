from collections import defaultdict
from fractions import Fraction
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import sql
from odoo.tools.misc import format_amount

from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload, stock_piece_quantity
from odoo.addons.ab_transfer.models.workflow import _uuid


from .stock import RECOUNT_PREFIX, RECOUNT_ENGINE as _RECOUNT


_PRICE_HISTORY = object()
_REVISION_FETCH = object()


class _RevisionHistory(fields.Json):
    def convert_to_record(self, value, record):
        # Normal reads, exports and stock calculations see only stock revisions.
        history = super().convert_to_record(value, record)
        if history and record.env.context.get('_price_history') is not _PRICE_HISTORY:
            history.pop('price_updates', None)
        return history or False

    def to_sql(self, model, alias):
        # Grouping, aggregation and text domains can bypass convert_to_record.
        # Only ORM field fetches and the scoped history report need the raw column.
        if model.env.context.get('_revision_fetch') is not _REVISION_FETCH:
            raise AccessError(_('Batch revisions are maintained by Inventory Management.'))
        return super().to_sql(model, alias)

    def update_db(self, model, columns):
        if not super().update_db(model, columns):
            return False
        # On a fresh install there is nothing to compute: NULL already means no revision history.
        corrections = model.env['ab_inventory_correction']
        return sql.table_exists(model.env.cr, corrections._table) and corrections._table_has_rows()


class Batch(models.Model):
    _inherit = 'ab_product_source'

    recount_request_ids = fields.One2many('ab_inventory_correction', 'source_id', readonly=True)
    revision_history = _RevisionHistory(compute='_compute_recount_history', store=True, readonly=True, copy=False)

    def _fetch_query(self, query, fields):
        if self._fields['revision_history'] not in fields:
            return super()._fetch_query(query, fields)
        batches = self.with_context(_revision_fetch=_REVISION_FETCH)
        return super(Batch, batches)._fetch_query(query, fields).with_env(self.env)

    def _batches_with_history(self):
        batches = self.with_context(_revision_fetch=_REVISION_FETCH)
        return batches.search_fetch(
            fields.Domain('revision_history', '!=', False), ['revision_history'], order='id'
        ).with_env(self.env)

    @api.depends('recount_request_ids.recount_revision', 'recount_request_ids.line_ids.recount_receipt')
    def _compute_recount_history(self):
        for source in self:
            history, stores, store_versions = {}, {}, {}
            for request in source.sudo().recount_request_ids.sorted(
                    lambda request: (request.recount_revision or {}).get('version', 0)):
                revision = request.recount_revision or {}
                if 'version' not in revision:
                    continue
                history.setdefault('1', revision['original'])
                history[str(revision['version'])] = {k: v for k, v in revision.items() if k != 'original'}
                for line in request.line_ids:
                    if (line.recount_receipt or {}).get('committed'):
                        stores[str(line.store_id.id)] = revision['version']
                        store_versions.setdefault(str(line.store_id.id), []).append(revision['version'])
            # Recounts rebuild the stock keys. Price changes have an independent lifetime.
            updates = source._price_events()
            if history:
                history.update(stores=stores, store_versions=store_versions)
            if updates:
                history['price_updates'] = updates
            source.revision_history = history or False

    def _price_events(self):
        self.ensure_one()
        history = self.with_context(_price_history=_PRICE_HISTORY).revision_history
        return (history or {}).get('price_updates', [])

    def _append_price_event(self, event):
        # The purchase confirmation already locked the source and validated the product.
        self.ensure_one()
        source = self.sudo().with_context(_price_history=_PRICE_HISTORY)
        history = source.revision_history or {}
        history.setdefault('price_updates', []).append(event)
        super(Batch, self.sudo()).write({'revision_history': history})

    def _recount_history(self):
        self.ensure_one()
        return self.sudo().revision_history or {}

    @api.model_create_multi
    def create(self, vals_list):
        if 'default_revision_history' in self.env.context or any('revision_history' in vals for vals in vals_list):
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
        stores = self._recount_movements().store_id
        self._check_store_company(stores)
        if not stores:
            raise ValidationError(_('No affected stores were found for this batch.'))
        self.write({'line_ids': [fields.Command.create({'store_id': store.id})
                                 for store in stores - self.line_ids.store_id]})

    def _recount_movements(self):
        self.ensure_one()
        return self.env['ab_inventory'].sudo().search(
            fields.Domain('source_id', '=', self.source_id.id)
            & fields.Domain('status', 'in', ('saved', 'pending_main', 'pending_store')), order='id',
        )

    def _prepare_recount_revision(self):
        self.ensure_one()
        source = self.source_id.sudo()
        unit = self.recount_uom_id
        category = self.recount_uom_category_id
        if not unit or unit not in self._recount_category_units(category):
            raise ValidationError(_('Select an active unit in the selected unit category.'))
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
                    original=original, **references) | self._recount_preserved_value(original, reference_per_piece)

    def _recount_preserved_value(self, original, rate):
        scale = rate / original['unit_factor']
        return dict(value_preserved=True, reference_price=original['reference_price'],
                    price=original['price'] * scale, unit_cost=original['unit_cost'] * scale)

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
            movements = self._recount_movements()
            movements.lock_for_update(allow_referencing=True)
            movements.invalidate_recordset(['status', 'store_id'])
            if movements.store_id - self.line_ids.store_id:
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

    @api.depends('recount_receipt', 'closed', 'decision', 'correction_id.correction_type')
    def _compute_recount_receipt(self):
        for line in self:
            details = line.recount_receipt or {}
            is_recount = line.correction_id.correction_type == 'recount'
            line.recount_delta = details.get('delta', 0)
            line.recount_balance = details.get('balance', 0)
            line.recount_status = (False if not is_recount else
                                   line.env._('Corrected Before Receipt') if details.get('pre_receipt') else
                                   line.env._('Applied') if line.closed else
                                   line.env._('Awaiting Branch Acknowledgement') if details.get('committed') else
                                   line.env._('Awaiting Branch Confirmation') if details and not details.get('draft') else
                                   line.env._('Rejected by Branch') if line.decision == 'disputed' else
                                   line.env._('Awaiting Central Quantity'))
            impact = details.get('value_impact') or {}
            if impact:
                currency = line.company_id.currency_id
                line.recount_status += ' — ' + line.env._(
                    'Value difference: purchase %(purchase)s, selling %(selling)s',
                    purchase=format_amount(line.env, impact['purchase'], currency),
                    selling=format_amount(line.env, impact['selling'], currency))

    def _lock_recount_draft(self):
        self.check_access('write')
        self._lock_correction_stock()
        if any(line.closed or line.correction_id.correction_type != 'recount'
               or line.decision not in ('awaiting', 'disputed')
               or line.recount_receipt and not line.recount_receipt.get('draft') for line in self):
            raise ValidationError(_('Only an unsent batch fix can be edited.'))

    def _recount_plan(self):
        self.ensure_one()
        request = self.correction_id
        moves = request._recount_movements().filtered(lambda move: move.store_id == self.store_id)
        moves.lock_for_update(allow_referencing=True)
        moves.invalidate_recordset(['status', 'qty'])
        saved = moves.filtered(lambda move: move.status == 'saved')
        pending = moves - saved
        if any(move.qty < 0 for move in pending):
            raise ValidationError(_('Resolve pending stock offsets before proposing a quantity.'))
        pending = pending.filtered('qty')
        if any(not move._batch_fix_receipt() for move in pending):
            raise ValidationError(_('Review the source receipt for this pending movement.'))
        balance = self._recount_line_balance() if saved else stock_piece_quantity(round(sum(pending.mapped('qty')), 6))
        if balance < 0:
            raise ValidationError(_('Review the negative stock balance before proposing a quantity.'))
        original = request.source_id._stock_batch_revision(self.store_id)
        old = Fraction(str(original['reference_per_piece']))
        new = Fraction(str(request.recount_revision['reference_per_piece']))
        return bool(saved), balance, pending, old / new

    def _recount_draft_values(self, balance, quantity, ratio):
        details = dict(draft=True, balance=stock_piece_payload(balance), delta=stock_piece_payload(quantity - balance),
                       rejections=(self.recount_receipt or {}).get('rejections', []))
        difference = Fraction(quantity) - Fraction(balance) * ratio
        if difference:
            revision = self.correction_id.recount_revision
            original = revision['original']
            scale = revision['reference_per_piece'] / original['unit_factor']
            details['value_impact'] = dict(purchase=float(difference) * original['purchase_price'] * scale,
                                           selling=float(difference) * original['price'] * scale)
        return details

    def action_suggest_recount_quantity(self):
        self.ensure_one()
        self._lock_recount_draft()
        _saved, balance, _pending, ratio = self._recount_plan()
        qty = Fraction(balance) * ratio
        if qty.denominator != 1 or not 0 <= qty < 2**31:
            raise ValidationError(_('The suggestion is not a whole quantity. Enter the verified whole quantity instead.'))
        qty = int(qty)
        self._set_workflow({'counted_pieces': qty, 'recount_receipt': self._recount_draft_values(balance, qty, ratio)})

    def write(self, vals):
        if set(vals) != {'counted_pieces'}:
            return super().write(vals)
        self._lock_recount_draft()
        quantity = vals['counted_pieces']
        if type(quantity) is not int or not 0 <= quantity < 2**31:
            raise ValidationError(_('Enter a non-negative whole physical count.'))
        for line in self:
            _saved, balance, _pending, ratio = line._recount_plan()
            line._set_workflow(dict(vals, recount_receipt=line._recount_draft_values(balance, quantity, ratio)))
        return True

    def action_send_recount_quantity(self):
        self.ensure_one()
        self._lock_recount_draft()
        draft = self.recount_receipt or {}
        saved, balance, pending, ratio = self._recount_plan()
        if not draft.get('draft') or stock_piece_quantity(draft['balance']) != balance:
            raise ValidationError(_('Set the corrected quantity again using the current balance.'))
        qty = self.counted_pieces
        delta = qty - balance
        plan = {}
        for item in pending:
            before = stock_piece_quantity(item.qty)
            after = Fraction(qty) if not saved and len(pending) == 1 else Fraction(before) * ratio
            if after.denominator != 1 or not 0 <= after < 2**31:
                raise ValidationError(_('Pending receipts must split into exact whole quantities. Review the source receipts.'))
            plan[str(item.id)] = dict(before=stock_piece_payload(before), after=int(after))
        active = self.env['ab_inventory_correction_line'].sudo().search([
            ('id', '!=', self.id), ('store_id', '=', self.store_id.id),
            ('correction_id.source_id', '=', self.correction_id.source_id.id), ('closed', '=', True),
        ])
        if any(set(plan).intersection((line.recount_receipt or {}).get('pending', {})) for line in active):
            raise ValidationError(_('An approved fix already covers a pending receipt. Complete that receipt first.'))
        if not saved and sum(item['after'] for item in plan.values()) != qty:
            raise ValidationError(_('A pending quantity override must belong to one verified receipt movement.'))
        version = self.version + 1
        move = self._create_recount_move(delta, 'pending_store') if saved and delta else self.env['ab_inventory']
        self._set_workflow(dict(version=version, decision='approved', discrepancy=False,
                                recount_receipt=dict(self._recount_draft_values(balance, qty, ratio),
                                                     draft=False, pending_only=not saved, pending=plan, hold_version=version,
                                                     movement=move.id or False, committed=False)))
        self._log_stock_event('recount_staged', delta, move, self.env.user.display_name)

    def _create_recount_move(self, delta, status, origin=False):
        self.ensure_one()
        receiver = self.env['ab_sales_sync_request']
        ref = RECOUNT_PREFIX + self.hold_key
        header = receiver._transfer_engine('ab_inventory_header').create(dict(
            header_ref=ref, store_id=self.store_id.id, to_store_id=self.store_id.id, model_ref=self._name, res_id=self.id))
        return receiver._transfer_engine('ab_inventory').with_context(_batch_recount=_RECOUNT).create(dict(
            header_id=header.id, header_ref=ref, store_id=self.store_id.id,
            source_id=self.correction_id.source_id.id, res_id=origin or self.id,
            qty=stock_piece_payload(delta), status=status))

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
                    state=self.decision, acknowledged=self.delivered,
                    ready=self.delivered and self.decision == 'approved' and bool(details) and not details.get('draft'),
                    committed=bool(details.get('committed')), pending=bool(details.get('pending_only')),
                    rejection=self.discrepancy or '', counted=self.counted_pieces if details and not details.get('draft') else None, balance=details.get('balance'), delta=details.get('delta'),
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
        ('recount_applied', 'Recount Applied at Branch'), ('fixed_before_receipt', 'Fixed Before Receipt'),
    ], ondelete={key: 'cascade' for key in (
        'recount_staged', 'recount_received', 'recount_applied', 'fixed_before_receipt',
    )})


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

    def _pre_receipt_fixes(self, replica, store, batches):
        lines = self.env['ab_inventory_correction_line'].sudo().search(
            fields.Domain('replica_id', '=', replica.id) & fields.Domain('store_id', '=', store.id)
            & fields.Domain('closed', '=', True) & fields.Domain('correction_id.state', '=', 'active')
            & fields.Domain('correction_id.correction_type', '=', 'recount')
            & fields.Domain('correction_id.source_id', 'in', batches),
        )
        fixes = {}
        for line in lines.filtered(lambda row: (row.recount_receipt or {}).get('pre_receipt')).sorted(
                lambda row: row.correction_id.recount_revision['version']):
            source = line.correction_id.source_id
            terms = dict(line.correction_id.recount_revision)
            fixes[source.id] = dict(batch=source.id, product_id=source.product_id.id,
                                    original=terms.pop('original'), revision=terms)
        return list(fixes.values())

    @api.model
    @api.readonly
    def inventory_management_receipt_fixes(self, serial, origin, store, batches, receipt=None):
        replica, stores = self._scope(serial, origin, write=True)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        if (not isinstance(batches, list) or not 0 < len(batches) <= 100
                or any(type(batch) is not int or not 0 < batch < 2**31 for batch in batches)):
            raise ValidationError(_('Invalid receipt batch fix request.'))
        received = self.env['ab_inventory'].sudo()._read_group(
            fields.Domain('store_id', '=', selected.id) & fields.Domain('source_id', 'in', batches)
            & fields.Domain('status', '=', 'saved') & fields.Domain('qty', '>=', 0), ['source_id'],
        )
        result = dict(store=store, fixes=self._pre_receipt_fixes(replica, selected, [source.id for source, in received]))
        if receipt is not None:
            if (not isinstance(receipt, dict) or set(receipt) != {'kind', 'key'}
                    or receipt['kind'] not in ('transfer', 'purchase', 'standalone')
                    or not isinstance(receipt['key'], str) or not 0 < len(receipt['key']) <= 36):
                raise ValidationError(_('Invalid receipt batch fix request.'))
            result['adjustments'] = self._receipt_recount_adjustments(replica, selected, batches, receipt)
        return result

    @api.model
    @api.readonly
    def inventory_management_pending_previews(self, serial, origin, store, receipts):
        replica, stores = self._scope(serial, origin, write=True)
        selected = stores.filtered(lambda record: record.code == store)
        if len(selected) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        if (not isinstance(receipts, list) or len(receipts) > 100 or any(
                not isinstance(item, dict) or set(item) != {'kind', 'key'}
                or item['kind'] not in ('purchase', 'transfer', 'standalone')
                or not isinstance(item['key'], str) or not 0 < len(item['key']) <= 36 for item in receipts)):
            raise ValidationError(_('Invalid receipt batch fix request.'))
        lines = self._correction_lines(replica, selected).filtered(lambda line: (
            line.correction_id.state == 'active' and (line.recount_receipt or {}).get('committed')))
        planned = {int(origin): (line, qty) for line in lines
                   for origin, qty in (line.recount_receipt or {}).get('pending', {}).items()}
        result = {}
        for movement in self.env['ab_inventory'].sudo().browse(list(planned)).exists():
            if movement.status != 'pending_store' or movement.store_id != selected:
                continue
            receipt = movement._batch_fix_receipt()
            if receipt not in receipts:
                continue
            line, qty = planned[movement.id]
            key = (receipt['kind'], receipt['key'], movement.source_id.id)
            row = result.setdefault(key, dict(receipt=receipt['key'], kind=receipt['kind'], batch=key[2],
                                              quantity=0, unit=line.correction_id.recount_revision['unit']))
            row['quantity'] += qty['after']
        return dict(store=store, rows=list(result.values()))

    def _receipt_recount_adjustments(self, replica, store, batches, receipt):
        lines = self.env['ab_inventory_correction_line'].sudo().search([
            ('store_id', '=', store.id), ('replica_id', '=', replica.id),
            ('correction_id.state', 'in', ('active', 'done')), ('correction_id.source_id', 'in', batches),
        ])
        posted = [(line, int(origin), item) for line in lines
                  for origin, item in (line.recount_receipt or {}).get('pending', {}).items() if item.get('adjustment')]
        source_moves = self.env['ab_inventory'].sudo().browse({origin for _line, origin, _item in posted}).exists()
        by_id = {move.id: move for move in source_moves}
        return [dict(batch=line.correction_id.source_id.id, movement=item['adjustment'],
                     quantity=item['after'] - item['before'], key=line.hold_key)
                for line, origin, item in posted if origin in by_id and by_id[origin]._batch_fix_receipt() == receipt]

    @api.model
    @api.readonly
    def transfer_receipt_sources(self, serial, origin, store, key):
        result = super().transfer_receipt_sources(serial, origin, store, key)
        replica, selected = self._transfer_scope(serial, origin, store, write=True)
        fixes = self._pre_receipt_fixes(replica, selected, [batch['batch'] for batch in result['batches']])
        return dict(result, fixes=fixes) if fixes else result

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
    def inventory_management_reject_recount(self, serial, origin, store, key, version, reason, operator):
        key = _uuid(key)
        selected, line = self._recount_scope(serial, origin, store, key)
        if (type(version) is not int or not isinstance(reason, str) or not 0 < len(reason.strip()) <= 4000
                or not isinstance(operator, str) or not 0 < len(operator.strip()) <= 512):
            raise ValidationError(_('Enter a rejection reason.'))
        self._transfer_lock(selected)
        line.invalidate_recordset()
        details = line.recount_receipt or {}
        if (line.decision == 'disputed' and line.version == version + 1
                and line.discrepancy == reason.strip() and details.get('rejected_version') == version):
            return {'store': store, 'key': key, 'state': 'rejected'}
        self._recount_offer(line, version)
        if details.get('committed'):
            raise ValidationError(_('Central has already confirmed this fix. Retry confirmation.'))
        if not details.get('pending_only'):
            move = self._recount_pending_move(line)
            move.with_context(_batch_recount=_RECOUNT).write({'status': 'cancelled'})
        rejections = [*details.get('rejections', []), dict(version=version, reason=reason.strip(),
                      operator=operator.strip(), at=fields.Datetime.to_string(fields.Datetime.now()))]
        line._set_workflow(dict(version=version + 1, decision='disputed', discrepancy=reason.strip(),
                                recount_receipt=dict(draft=True, rejected_version=version, rejections=rejections,
                                                     balance=details['balance'], delta=details['delta'])))
        line._record_event('disputed', operator.strip(), line.counted_pieces)
        return {'store': store, 'key': key, 'state': 'rejected'}

    def _recount_offer(self, line, version):
        line._recount_validate_line(version)
        details = line.recount_receipt
        if not details or details.get('draft') or details.get('hold_version') != version:
            raise ValidationError(_('The store recount has not been staged.'))
        source = line.correction_id.source_id
        revision = dict(line.correction_id.recount_revision)
        original = revision.pop('original')
        return dict(store=line.store_id.code, key=line.hold_key, version=version, batch=source.id,
                    product_id=source.product_id.id, balance=details['balance'], delta=details['delta'],
                    movement=details['movement'], original=original, revision=revision,
                    pending=bool(details.get('pending_only')), counted=line.counted_pieces)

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
        details = line.recount_receipt
        if not details['committed']:
            if offer['pending']:
                saved, balance, pending, _ratio = line._recount_plan()
                original = {str(move.id): stock_piece_payload(move.qty) for move in pending}
                if saved or balance != stock_piece_quantity(offer['balance']) or original != {
                        key: item['before'] for key, item in details['pending'].items()}:
                    raise ValidationError(_('Stock changed after Central proposed the fix. Reject it for review.'))
                line._set_workflow(dict(closed=True, version=line.version + 1,
                                        recount_receipt=dict(details, committed=True, pre_receipt=True)))
                line._record_event('fixed_before_receipt', operator.strip(), offer['delta'])
            else:
                if line._recount_line_balance() != stock_piece_quantity(offer['balance']):
                    raise ValidationError(_('Stock changed after Central proposed the fix. Reject it for review.'))
                move = self._recount_pending_move(line)
                move.with_context(_batch_recount=_RECOUNT).write({'status': 'saved'})
                line._set_workflow({'recount_receipt': dict(details, committed=True)})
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
                   or history[str(version)].get('corrected_sale_unit_id')
                   for version in history.get('stores', {}).values()):
                raise ValidationError(_('Stock notices for a batch recounted in another unit category require review.'))
        return super().create(vals_list)

    def _batch_fix_receipt(self):
        self.ensure_one()
        if self.model_ref == 'ab_purchase_line':
            line = self.env['ab_purchase_line'].sudo().browse(self.res_id).exists()
            return dict(kind='purchase', key=str(line.header_id.id)) if line else False
        if self.model_ref == 'ab_transfer_line' and (self.header_ref or '').startswith('transfer/'):
            return dict(kind='transfer', key=self.header_ref.removeprefix('transfer/'))
        if self.model_ref == 'ab_inventory' and self.header_id:
            return dict(kind='standalone', key=str(self.header_id))
        return False

    def write(self, vals):
        if (self.filtered(lambda move: (move.header_ref or '').startswith(RECOUNT_PREFIX))
                and self.env.context.get('_batch_recount') is not _RECOUNT):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
        receiving = self.filtered(lambda move: move.status == 'pending_store' and move.qty > 0) if (
            vals.get('status') == 'saved' and self.env.context.get('_batch_recount') is not _RECOUNT) else self.browse()
        result = super().write(vals)
        if receiving:
            receiving._post_receipt_batch_deltas()
        return result

    def _post_receipt_batch_deltas(self):
        lines = self.env['ab_inventory_correction_line'].sudo().search([
            ('store_id', 'in', self.store_id.ids), ('correction_id.source_id', 'in', self.source_id.ids),
            ('correction_id.correction_type', '=', 'recount'), ('correction_id.state', '=', 'active'),
        ], order='id')
        pending = defaultdict(list)
        for line in lines:
            details = line.recount_receipt or {}
            if details.get('committed'):
                for origin in details.get('pending', {}):
                    pending[origin].append(line)
        for origin in self:
            candidates = pending.get(str(origin.id), [])
            if not candidates:
                continue
            if len(candidates) != 1:
                raise ValidationError(_('More than one fix targets this pending movement. Review it before receipt.'))
            line = candidates[0]
            if origin.store_id != line.store_id or origin.source_id != line.correction_id.source_id:
                raise ValidationError(_('The pending movement no longer matches the approved fix.'))
            details = line.recount_receipt
            entries = dict(details['pending'])
            key = str(origin.id)
            entry = entries[key]
            if entry['before'] != origin.qty:
                raise ValidationError(_('The pending movement no longer matches the approved fix.'))
            delta = entry['after'] - entry['before']
            if delta and not entry.get('adjustment'):
                move = line._create_recount_move(delta, 'saved', origin.id)
                line._log_stock_event('recount_received', delta, move)
                entries[key] = dict(entry, adjustment=move.id)
                line._set_workflow({'recount_receipt': dict(details, pending=entries)})

    @api.ondelete(at_uninstall=False)
    def _keep_recount_moves(self):
        if self.filtered(lambda move: (move.header_ref or '').startswith(RECOUNT_PREFIX)):
            raise AccessError(_('Receive the adjustment through Inventory Management.'))
