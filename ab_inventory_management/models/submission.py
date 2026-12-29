import re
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
    def _new_batch(self, number, company):
        if (not (self.env.user.has_group(MODERATOR) or self._admin_price_edit()) or company not in self.env.companies
                or type(number) is not int or number <= 0):
            raise AccessError(_('Select a batch in the correction company.'))
        inventory = self.env['ab_inventory'].sudo()
        move = inventory.search([
            ('source_id', '=', number), ('store_id.sales_company_id', '=', company.id),
            ('status', 'in', ('saved', 'pending_main', 'pending_store')),
        ], limit=1)
        if move:
            return move.source_id
        if self._admin_price_edit():
            source = self.env['ab_product_source'].browse(number).exists()
            if source and not inventory.search_count(fields.Domain('source_id', '=', number), limit=1):
                return source
        raise AccessError(_('Select a batch in the correction company.'))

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
        eligible = fields.Domain('inventory_correction_move_ids', 'any',
                                 fields.Domain('store_id.sales_company_id', '=', self.env.company.id)
                                 & fields.Domain('status', 'in', ('saved', 'pending_main', 'pending_store')))
        batches = self.env['ab_product_source'].sudo()
        number = batches._batch_search_id(term)
        matches = batches.search(eligible & fields.Domain('id', '=', number)) if number else batches
        if not (number and term.startswith('[')):
            # Match the product catalog once, then use the indexed batch product IDs.
            # A numeric code or barcode may also be an eligible batch number.
            prefix = re.sub(r'\*|  ', '%', term) + '%'
            products = self.env['ab_product'].sudo().with_context(active_test=False).search(
                fields.Domain('name', '=ilike', prefix)
                | fields.Domain('code', '=ilike', term)
                | fields.Domain('barcode_ids.name', '=ilike', term)
            )
            if products:
                matches |= batches.search(eligible & fields.Domain('product_id', 'in', products.ids),
                                          order='id desc', limit=15)
        return [dict(id=batch.id, label=batch.display_name) for batch in matches[:15]]

    @api.model
    def _picker_company(self, request_id):
        if not self.env.user.has_group(MODERATOR):
            raise AccessError(_('Inventory Management access is required.'))
        if not request_id:
            return self.env.company
        if type(request_id) is not int or request_id <= 0:
            raise AccessError(_('Select a batch in the correction company.'))
        request = self.browse(request_id).exists()
        if not request:
            raise AccessError(_('Select a batch in the correction company.'))
        request._check_correction_scope()
        return request.company_id

    @api.model
    def _picker_domain(self, company):
        return fields.Domain('store_id.sales_company_id', '=', company.id) & self._correction_move_domain()

    @api.model
    def _correction_move_domain(self):
        return (
            fields.Domain('status', '=', 'saved')
            | (fields.Domain('status', 'in', ('pending_main', 'pending_store'))
               & ~fields.Domain('header_ref', '=like', RECOUNT_PREFIX + '%'))
        )

    @api.model
    @api.readonly
    def search_correction_products(self, term, request_id=False):
        company = self._picker_company(request_id)
        if not isinstance(term, str) or not term.strip() or len(term) > 120:
            return []
        term = term.strip()
        catalog = self.env['ab_product'].sudo().with_context(active_test=False)
        exact = catalog.search(fields.Domain('code', '=ilike', term)
                               | fields.Domain('barcode_ids.name', '=ilike', term))
        prefix = re.sub(r'\*|  ', '%', term) + '%'
        candidates = exact | catalog.search(fields.Domain('name', '=ilike', prefix), order='name, id')
        sources = self.env['ab_product_source'].sudo()
        eligible = fields.Domain('inventory_correction_move_ids', 'any', self._picker_domain(company))
        found = []
        for start in range(0, len(candidates), 100):
            page = candidates[start:start + 100]
            groups = sources._read_group(eligible & fields.Domain('product_id', 'in', page.ids), ['product_id'])
            ids = {product.id for product, in groups}
            found.extend(dict(id=p.id, name=p.display_name, code=p.code) for p in page if p.id in ids)
            if len(found) >= 15:
                break
        return found[:15]

    @api.model
    @api.readonly
    def correction_product_batches(self, product_id, page=0, batch_filter='', history=False,
                                   request_id=False, selected=False, all_matching=False):
        company = self._picker_company(request_id)
        if (type(page) is not int or page < 0 or not isinstance(batch_filter, str)
                or len(batch_filter) > 20 or type(history) is not bool or type(all_matching) is not bool):
            raise ValidationError(_('Enter a valid batch ID.'))
        if not product_id and request_id:
            product_id = self.browse(request_id).sudo().source_id.product_id.id
        if type(product_id) is not int or not 0 < product_id < 2**31:
            raise AccessError(_('Select a batch in the correction company.'))
        domain = self._picker_domain(company) & fields.Domain('source_id.product_id', '=', product_id)
        groups = self.env['ab_inventory'].sudo()._read_group(
            domain, ['source_id', 'store_id', 'status'], ['qty:sum'])
        if not groups:
            raise AccessError(_('Select a batch in the correction company.'))
        product = groups[0][0].product_id
        by_batch = {}
        for source, store, status, qty in groups:
            stores = by_batch.setdefault(source.id, {})
            row = stores.setdefault(store.id, dict(saved=0, pending_main=0, pending_store=0))
            row[status] = stock_piece_payload(stock_piece_quantity(round(qty, 6)))
        active = {key for key, stores in by_batch.items() if any(any(s.values()) for s in stores.values())}
        if selected and (type(selected) is not int or selected not in by_batch):
            raise AccessError(_('Select a batch in the correction company.'))
        query = batch_filter.strip().replace(',', '')
        if query and not (query.isascii() and query.isdecimal()):
            raise ValidationError(_('Enter a valid batch ID.'))
        ids = sorted((key for key in by_batch if (history or key in active or key == selected)
                      and query in str(key)), reverse=True)
        if all_matching:
            return [key for key in ids if key in active]
        size = 15
        if selected in ids:
            page = ids.index(selected) // size
        page = min(page, max(0, (len(ids) - 1) // size))
        visible = ids[page * size:(page + 1) * size]
        store_ids = {store for key in visible for store in by_batch[key]}
        stores = self.env['ab_store'].sudo().browse(sorted(store_ids))
        rows = [self._picker_row(source, by_batch[source.id], stores)
                for source in self.env['ab_product_source'].sudo().browse(visible)]
        return dict(product=dict(id=product.id, name=product.display_name, code=product.code,
                                 price=product.default_price, category=product.uom_category_id.display_name,
                                 priced=bool(product.is_priced)),
                    batches=rows, total=len(ids), page=page, size=size)

    @api.model
    def _picker_row(self, source, balances, stores):
        history = source._recount_history()
        rows = []
        for store in stores.filtered(lambda item: item.id in balances):
            values = balances[store.id]
            unit = source.uom_id.display_name
            if history:
                unit = source._stock_batch_revision(store)['unit']
            rows.append(dict(values, id=store.id, name=store.display_name, unit=unit,
                             total=round(sum(values.values()), 6)))
        return dict(id=source.id, expiry=fields.Date.to_string(source.exp_date), price=source.price,
                    unit=' / '.join(dict.fromkeys(row['unit'] for row in rows)),
                    total=round(sum(row['total'] for row in rows), 6), stores=rows,
                    active=any(any(values.values()) for values in balances.values()))

    @api.model
    @api.readonly
    def preview_correction(self, number, include_impact=False, request_id=False, product_id=False):
        company = self._picker_company(request_id)
        source = self._new_batch(number, company)
        if product_id and (type(product_id) is not int or product_id != source.product_id.id):
            raise AccessError(_('Select a batch in the correction company.'))
        draft = self.sudo().new({'source_id': source.id, 'company_id': company.id})
        moves = draft._workflow_stock()
        draft._check_store_company(moves.store_id)
        labels = {'saved': _('Saved'), 'pending_main': _('Pending Main'), 'pending_store': _('Pending Store')}
        rows = [
            dict(id=store.id, name=store.display_name,
                 status=' / '.join(label for key, label in labels.items() if key in stock.mapped('status')))
            for store, stock in moves.grouped('store_id').items()
        ]
        result = dict(stores=rows, snapshot=draft._stock_stamp(moves))
        if product_id:
            result['batch'] = self._balance_preview(source, moves)
        if include_impact is True:
            result['impact'] = self.with_company(company)._product_stock_impact(source)
        return result

    @api.model
    def _balance_preview(self, source, moves):
        balances = {
            store.id: {status: stock_piece_payload(stock_piece_quantity(round(sum(
                move.qty for move in stock if move.status == status), 6)))
                for status in ('saved', 'pending_main', 'pending_store')}
            for store, stock in moves.grouped('store_id').items()
        }
        row = self._picker_row(source, balances, moves.store_id.sorted('id'))
        if not row['active']:
            raise ValidationError(_('Stock changed. Refresh balances and review the quantities again.'))
        return row

    @api.model
    def _selected_batches(self, product_id, numbers):
        company = self._picker_company(False)
        if (type(product_id) is not int or not 0 < product_id < 2**31
                or not isinstance(numbers, list) or not numbers
                or any(type(key) is not int or not 0 < key < 2**31 for key in numbers)
                or len(set(numbers)) != len(numbers)):
            raise ValidationError(_('Select distinct batches of one product.'))
        sources = self.env['ab_product_source'].sudo().search(
            fields.Domain('id', 'in', numbers) & fields.Domain('product_id', '=', product_id),
            order='id',
        )
        if len(sources) != len(numbers):
            raise AccessError(_('Select a batch in the correction company.'))
        stock = self.env['ab_inventory'].sudo().search(
            fields.Domain('source_id', 'in', numbers) & self._correction_move_domain(), order='id',
        )
        self.new({'company_id': company.id})._check_store_company(stock.store_id)
        grouped = stock.grouped('source_id')
        if len(grouped) != len(sources):
            raise AccessError(_('Select a batch in the correction company.'))
        return sources, grouped

    @api.model
    def _review_batch(self, source, moves):
        # Version 1 can already be preserved in history, independently of the source fields.
        if not source._recount_history().get('1') and not all(
            0 < factor <= 10**12 for factor in (
                source.basis_box_factor, source.basis_unit_factor, source.basis_physical_per_box,
            )
        ):
            raise ValidationError(_('The original unit conversion is missing or invalid.'))
        return self._balance_preview(source, moves)

    @api.model
    @api.readonly
    def review_selected_batches(self, product_id, numbers):
        sources, grouped = self._selected_batches(product_id, numbers)
        rows = []
        failed = []
        for source in sources:
            moves = grouped[source]
            try:
                row = self._review_batch(source, moves)
                row['snapshot'] = self._stock_stamp(moves)
            except ValidationError as error:
                failed.append(dict(id=source.id, reason=str(error)))
                continue
            for store in row['stores']:
                stages = {move[2] for move in row['snapshot'] if move[1] == store['id']}
                store.update(has_saved='saved' in stages, has_pending=bool(stages - {'saved'}))
            rows.append(row)
        return dict(batches=rows, failed=failed, manager=self.env.user.has_group(MANAGER))

    @api.model
    def _check_unit_manager(self):
        if not self.env.user.has_group(MANAGER):
            raise AccessError(_('Inventory Management Manager access is required.'))

    @api.model
    def submit_selected_batches(self, product_id, rows, kind, reason, price=False, category=False, unit=False, sales_unit=False):
        if kind in ('batch_unit', 'unit'):
            self._check_unit_manager()
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValidationError(_('Select distinct batches of one product.'))
        sources, grouped = self._selected_batches(product_id, [row.get('id') for row in rows])
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError(_('Enter a reason on a draft correction.'))
        values = dict(new_type=kind, reason=reason.strip())
        if kind == 'price':
            if type(price) not in (float, int) or not 0 < price < 10**12:
                raise ValidationError(_('Enter a valid corrected selling price.'))
            values['selling_price'] = price
        elif kind == 'batch_unit':
            if any(type(key) is not int or not 0 < key < 2**31 for key in (category, unit, sales_unit)):
                raise ValidationError(_('Select an active stock unit in the corrected category.'))
            values.update(product_category=category, stock_unit=unit, sales_unit=sales_unit)
        else:
            raise ValidationError(_('Select a current correction type.'))

        submitted = {row['id']: row for row in rows}
        request_ids = []
        failed = []
        for source in sources:
            try:
                draft = self._selected_batch_draft(source, grouped[source], submitted[source.id], values)
                # Roll back the draft, store lines and any staged changes together for this batch.
                with self.env.cr.savepoint():
                    request = self.create(draft)
                    request.action_request_hold()
            except ValidationError as error:
                failed.append(dict(id=source.id, reason=str(error)))
            else:
                request_ids.append(request.id)
        return dict(request_ids=request_ids, failed=failed)

    @api.model
    def _selected_batch_draft(self, source, moves, row, values):
        self._review_batch(source, moves)
        if row.get('snapshot') != self._stock_stamp(moves) or row.get('price') != source.price:
            raise ValidationError(_('Batch %s changed. Reopen the review before submitting.', source.id))
        counts = row.get('counts', [])
        if values['new_type'] == 'batch_unit' and (
            not isinstance(counts, list) or len(counts) != len(moves.store_id)
            or any(not isinstance(item, dict) or type(item.get('store_id')) is not int
                   or item.get('counts_confirmed') is not True
                   or any(type(item.get(key)) is not int or not 0 <= item[key] < 2**31
                          for key in ('saved_count', 'pending_count')) for item in counts)
            or {item['store_id'] for item in counts} != set(moves.store_id.ids)
        ):
            raise ValidationError(_('Batch %s needs verified counts for every store.', source.id))
        draft = dict(values, batch_number=source.id)
        if values['new_type'] == 'batch_unit':
            draft.update(stock_snapshot=row['snapshot'], line_ids=[Command.create({
                key: item[key] for key in ('store_id', 'saved_count', 'pending_count', 'counts_confirmed')
            }) for item in counts])
        return draft

    @api.model
    def _take_store_preview(self, vals):
        # The browser sends virtual rows. Never execute its replacement commands
        # against persisted store records or accept its snapshot as authoritative.
        if 'stock_snapshot' not in vals:
            return None
        snapshot = vals.pop('stock_snapshot')
        if not snapshot:
            if ('batch_number' in vals and vals.get('line_ids')
                    and all(cmd[0] == Command.SET and not cmd[2] for cmd in vals['line_ids'])):
                vals.pop('line_ids')
            return None
        counts = {}
        for command in vals.pop('line_ids', []):
            if command[0] == Command.SET and not command[2]:
                continue
            if command[0] != Command.CREATE or not isinstance(command[2], dict):
                raise AccessError(_('Only the correction workflow can set store progress.'))
            row = dict(command[2])
            store = row.pop('store_id', None)
            if (type(store) is not int or store in counts
                    or set(row) - {'saved_count', 'pending_count', 'counts_confirmed'}):
                raise AccessError(_('Only the correction workflow can set store progress.'))
            counts[store] = row
        return snapshot, counts

    def _apply_store_preview(self, preview):
        self.ensure_one()
        snapshot, counts = preview
        if snapshot != self.stock_snapshot or set(counts) != set(self.line_ids.store_id.ids):
            raise ValidationError(_('Stock changed. Refresh balances and review the quantities again.'))
        if self.correction_type == 'unit':
            for line in self.line_ids:
                line.write(dict(saved_count=0, pending_count=0, counts_confirmed=False) | counts[line.store_id.id])

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        batch_only = []
        previews = []
        for inputs in vals_list:
            vals = dict(inputs)
            previews.append(self._take_store_preview(vals))
            kind = vals.pop('new_type', None) or vals.get('correction_type', 'price')
            if kind in ('unit', 'batch_unit'):
                self._check_unit_manager()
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
        for request, only, preview in zip(requests, batch_only, previews):
            if only:
                request._set_request_workflow({'recount_revision': {'batch_only': True}})
            if not request.line_ids and (not request._admin_price_edit() or request._workflow_stock()):
                request.action_find_affected_branches()
            if preview:
                request._apply_store_preview(preview)
        return requests

    def write(self, vals):
        vals = dict(vals)
        preview = self._take_store_preview(vals)
        if preview:
            self.ensure_one()
        kind = vals.pop('new_type', None)
        if kind is not None:
            vals['correction_type'] = 'unit' if kind == 'batch_unit' else kind
        if vals.get('correction_type') == 'unit':
            self._check_unit_manager()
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
        changed_batch = self.filtered(
            lambda request: request.correction_type in NEW_TYPES and request.sudo().source_id.id != vals['source_id']
        ) if 'source_id' in vals else self.browse()
        result = super().write(vals)
        if {'source_id', 'company_id', 'correction_type'} & vals.keys():
            current = self.filtered(lambda request: request.correction_type in NEW_TYPES)
            for request in current:
                values = {'stock_snapshot': False} if {'source_id', 'company_id'} & vals.keys() else {}
                if kind is not None:
                    values['recount_revision'] = {'batch_only': True} if kind == 'batch_unit' else False
                if values:
                    request._set_request_workflow(values)
        if changed_batch:
            changed_batch.line_ids._set_workflow({'saved_count': 0, 'pending_count': 0, 'counts_confirmed': False})
        if preview or {'source_id', 'company_id'} & vals.keys():
            for request in self.filtered(lambda r: r.correction_type in NEW_TYPES):
                request.action_find_affected_branches()
                if preview:
                    request._apply_store_preview(preview)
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
        # Includes edits to an existing draft, its store rows and the submission action.
        if any(request.correction_type == 'unit' for request in current):
            self._check_unit_manager()
        if not (self.env.user.has_group(MODERATOR) or self._admin_price_edit()):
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
        if self.state not in ('draft', 'approval') or not (self.reason or '').strip():
            raise ValidationError(_('Enter a reason on a draft correction.'))
        if self.correction_type == 'unit' or self.state == 'approval':
            self._check_unit_manager()
        self._check_submission_stock()
        if (self._submission_kind() == 'unit'
                and self.env.context.get('inventory_confirm_product_effect') is not True):
            raise ValidationError(_('Confirm the product-wide impact warning before submitting.'))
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
            raise ValidationError(_('Stock changed. Refresh balances and review the quantities again.'))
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
            if not category or self.stock_unit not in eligible or self.sales_unit not in eligible:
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

    def _batch_package_terms(self, price):
        self.ensure_one()
        self._product_values()
        sales = self.sales_unit
        return dict(batch_only=True, reference_per_piece=self.stock_unit.factor,
                    stock_reference_per_piece=self.stock_unit.factor, sales_uom_id=sales.id,
                    sales_unit_name=sales.with_context(lang='en_US').name,
                    batch_sales_factor=sales.factor, corrected_sale_unit_id=sales.id,
                    reference_price=price / sales.factor)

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

    def _check_active_corrections(self, source):
        self.ensure_one()
        active = (
            fields.Domain('id', '!=', self.id)
            & fields.Domain('state', '=', 'active')
            & fields.Domain('source_id.product_id', '=', source.product_id.id)
            & fields.Domain('line_ids.closed', '=', False)
        )
        product_wide = self._submission_kind() == 'unit'
        if not product_wide:
            active &= fields.Domain('source_id', '=', source.id) | fields.Domain('correction_type', '=', 'unit')
        if any(product_wide or request.source_id == source or request._submission_kind() == 'unit'
               for request in self.sudo().search(active)):
            raise ValidationError(_('Resolve the active correction for this product first.'))

    def _apply_corrected_selling_price(self):
        self.ensure_one()
        source = self.sudo().with_context({}).source_id
        super(PostedBatchGuard, source).write({'price': self.selling_price})

    def _submit_correction(self):
        self.ensure_one()
        receiver = self.env['ab_sales_sync_request']
        receiver._transfer_lock(self.line_ids.store_id)
        source = self.sudo().with_context({}).source_id
        source.product_id.lock_for_update(allow_referencing=True)
        source.lock_for_update(allow_referencing=True)
        source.invalidate_recordset()
        moves = self._check_submission_stock()
        self._check_active_corrections(source)
        batch_only = self._submission_kind() == 'batch_unit'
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
                                     terms['reference_per_piece'], terms.get('sales_uom_id'),
                                     terms.get('batch_sales_factor')) for terms in before.values()}) != 1:
            raise ValidationError(_('Reconcile the batch revisions across affected stores before correcting its price.'))
        plans = []
        for line in self.line_ids.sudo():
            store = line.store_id
            price_only = self.correction_type == 'price'
            replica = receiver._price_replicas(store) if price_only else receiver._transfer_enrollments(store)
            if len(replica) > 1 or (not price_only and (
                    not replica or not (store.active and store.allow_sale and store.allow_transfer))):
                raise ValidationError(_('Every affected store needs one enrolled transfer replica.'))
            plan = line._plan_submission(data_by_store[store], before[store.id])
            if price_only and not replica:
                plan['saved'] = False
            plans.append((line, replica, plan))

        if product_values:
            # The approved product-wide workflow is the only path through the sourced-product guard.
            super(ProductSourceGuard, source.product_id).write(product_values)
        if not unit_change:
            self._apply_corrected_selling_price()

        # Keep the original version readable before any current values can be used for historical sales.
        factor = self.stock_unit.factor if unit_change else original['unit_factor']
        base = before[self.line_ids[0].store_id.id]
        price_factor = base.get('batch_sales_factor') or (
            base['reference_per_piece'] if base.get('stock_reference_per_piece') else base['unit_factor'])
        terms = dict(base, original=original, version=version, price=source.price,
                     reference_price=source.price / price_factor)
        if unit_change:
            label = self.stock_unit.with_context(lang='en_US').name
            if batch_only:
                label = f"{label} ({self.product_category.with_context(lang='en_US').name})"
            terms.update(uom_id=self.stock_unit.id, unit=label, unit_factor=factor,
                         category_id=self.product_category.id)
            if batch_only:
                terms.update(self._batch_package_terms(source.price))
            else:
                terms.update(reference_per_piece=factor, corrected_sale_unit_id=self.sales_unit.id,
                             reference_price=source.price / factor)
                for key in ('batch_only', 'stock_reference_per_piece', 'sales_uom_id', 'batch_sales_factor', 'sales_unit_name'):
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
        store = self.store_id.display_name
        if not self.counts_confirmed:
            raise ValidationError(_('%s: Enter the remaining stock and tick Verified in the Stores table.', store))
        if not 0 <= self.saved_count < 2**31 or not 0 <= self.pending_count < 2**31:
            raise ValidationError(_('%s: Enter non-negative whole quantities for saved and pending stock.', store))
        if not saved and self.saved_count:
            raise ValidationError(_('%s: There is no saved stock movement. Set Saved Qty to zero.', store))
        if not pending and self.pending_count:
            raise ValidationError(_('%s: There is no pending stock movement. Set Pending Qty to zero.', store))
        if balance < 0:
            raise ValidationError(_('%s: Resolve the negative saved balance before recounting.', store))
        for move in pending:
            if move.qty < 0 or not move._batch_fix_receipt():
                raise ValidationError(_(
                    '%(store)s: Check pending movement %(move)s. It has a negative quantity or no verified receipt.',
                    store=store, move=move.id,
                ))
        request = self.correction_id
        product = request.source_id.product_id
        previous_rate = Fraction(str(before['reference_per_piece']))
        if request._submission_kind() == 'batch_unit':
            unit = product.uom_id if before.get('corrected_sale_unit_id') else request.source_id.uom_sales_id or product.uom_id
            previous_package = before.get('batch_sales_factor') or unit.factor
            ratio = (previous_rate / Fraction(str(previous_package))
                     * Fraction(str(request.sales_unit.factor)) / Fraction(str(request.stock_unit.factor)))
        else:
            ratio = previous_rate / Fraction(str(request.stock_unit.factor))
            if product.uom_category_id != request.product_category:
                ratio *= Fraction(str(request.sales_unit.factor)) / Fraction(str(product.uom_id.factor))
        entries = {}
        for move in pending:
            original = stock_piece_quantity(move.qty)
            corrected = Fraction(self.pending_count) if len(pending) == 1 else Fraction(original) * ratio
            if corrected.denominator != 1 or not 0 <= corrected < 2**31:
                raise ValidationError(_('%s: Resolve pending receipts that cannot be converted into whole quantities.', store))
            entries[str(move.id)] = dict(before=stock_piece_payload(original), after=int(corrected))
        if sum(entry['after'] for entry in entries.values()) != self.pending_count:
            raise ValidationError(_('%s: Pending Qty must match the total across the verified receipts.', store))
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
    def inventory_management_requests(self, serial, origin, store, prices_only=False, after=0):
        if type(prices_only) is not bool or type(after) is not int or after < 0:
            raise ValidationError(_('Refresh the correction request.'))
        replica, selected = self._price_scope(serial, origin, store)
        if prices_only:
            rows = self.env['ab_inventory_correction_line'].sudo().search([
                ('replica_id', '=', replica.id), ('store_id', '=', selected.id), ('id', '>', after),
                ('correction_id.correction_type', '=', 'price'), ('submission_status', '=', 'awaiting'),
            ], order='id', limit=100)
            return dict(store=store, rows=[line._submission_offer() for line in rows],
                        next=rows[-1].id if len(rows) == 100 else 0)
        rows = self._visible_correction_lines(replica, selected).filtered(
            lambda line: line.submission_status in ('awaiting', 'applied'))
        return dict(store=store, enabled=True, rows=[line._submission_offer() for line in rows])

    def _submission_line(self, serial, origin, store, key, version):
        replica, selected = self._price_scope(serial, origin, store)
        key = _uuid(key)
        if type(version) is not int or version != 1:
            raise ValidationError(_('Refresh the correction request.'))
        lines = self._visible_correction_lines(replica, selected).filtered(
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
    def inventory_management_request_applied(self, serial, origin, store, key, version, operator, package=None):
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
            revision = request.recount_revision
            if revision.get('batch_sales_factor') and package != [
                revision[name] for name in ('version', 'sales_uom_id', 'batch_sales_factor',
                                            'uom_id', 'reference_per_piece')
            ]:
                raise ValidationError(_('The staged movement no longer matches the correction.'))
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
            if offer['kind'] in ('unit', 'price'):
                latest[offer['batch'], offer['kind']] = {field: offer[field] for field in (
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
