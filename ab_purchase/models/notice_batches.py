from collections import defaultdict
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


_CORRECTED_AMOUNT_FIELDS = {'use_corrected_amounts', 'corrected_total', 'corrected_tax'}


class NoticeBatches(models.Model):
    _inherit = 'ab_purchase_notice_header'

    has_unrelated_return_batches = fields.Boolean(compute='_compute_notice_return_review')
    needs_return_amount_correction = fields.Boolean(compute='_compute_notice_return_review')

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            if values.get('active') is False and values.get('status', 'pending') != 'pending':
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
        records = super().create(vals_list)
        for record in records:
            if not record.active and (record.status != 'pending' or record.sudo().je_header_id.is_posted):
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
        return records

    def write(self, vals):
        if _CORRECTED_AMOUNT_FIELDS.intersection(vals) or 'line_ids' in vals:
            self._check_notice_draft_editable()
        if _CORRECTED_AMOUNT_FIELDS.intersection(vals):
            if any(row.status != 'pending' or row.sudo().je_header_id.is_posted for row in self):
                raise ValidationError(_('Corrected amounts can only be changed on a draft purchase notice.'))
        if 'active' in vals:
            self.check_access('write')
            changing = self.filtered(lambda row: row.active != bool(vals['active']))
            self._lock_submission_rows(changing)
            moved = self.env['ab_inventory'].sudo().search_count(
                fields.Domain('model_ref', '=', 'ab_purchase_notice_line')
                & fields.Domain('res_id', 'in', changing.line_ids.ids))
            if moved or any(row.status != 'pending' or row.sudo().je_header_id.is_posted for row in changing):
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
        if 'purchase_header_id' in vals:
            for record in self:
                changed = vals['purchase_header_id'] != record.purchase_header_id.id
                if changed and (record.status != 'pending' or record.line_ids):
                    raise ValidationError(_('Remove draft lines before changing the invoice.'))
        return super().write(vals)

    @api.constrains('purchase_header_id', 'supplier_id')
    def _check_linked_invoice_scope(self):
        self.constrains_ab_purchase_header()

    def _unrelated_notice_sources(self, sources):
        self.ensure_one()
        if self.notice_type != 'credit_notice':
            return sources.browse()
        if self.purchase_header_id:
            return sources - self.purchase_header_id.line_ids.source_id
        return sources.sudo().filtered(
            lambda source: len(source.purchase_line_ids.header_id) != 1
            or source.purchase_line_ids.header_id.supplier_id != self.supplier_id.sudo()
        ).with_env(sources.env)

    def _notice_return_review(self, lines):
        self.ensure_one()
        unrelated = self._unrelated_notice_sources(lines.source_id)
        if not unrelated or not self.purchase_header_id:
            return bool(unrelated), bool(unrelated)
        if (self.purchase_header_id.total_extra_discount
                or any(unrelated.sudo().purchase_line_ids.mapped('disc_tax_no_effect_value'))):
            return True, True
        invoice_sources = self.purchase_header_id.line_ids.source_id.grouped('product_id')
        for source in unrelated:
            references = invoice_sources.get(source.product_id)
            if not references or not source._has_purchase_stock_basis():
                return True, True
            for original in references:
                if (not original._has_purchase_stock_basis()
                        or float_compare(source.purchase_price * source._from_physical(1),
                                         original.purchase_price * original._from_physical(1), precision_digits=6)
                        or source.taxes_ids != original.taxes_ids
                        or float_compare(source.extra_discount_percentage, original.extra_discount_percentage,
                                         precision_digits=3)):
                    return True, True
        return True, False

    @api.depends('notice_type', 'supplier_id', 'purchase_header_id.total_extra_discount',
                 'purchase_header_id.line_ids.source_id', 'line_ids.source_id', 'line_ids.qty', 'line_ids.bonus')
    def _compute_notice_return_review(self):
        for notice in self:
            unrelated, correction = notice._notice_return_review(notice._notice_lines_to_post())
            notice.has_unrelated_return_batches = unrelated
            notice.needs_return_amount_correction = correction

    def _notice_native_stock_sources(self, sources=None):
        if self.env['ab_purchase_header']._uses_store_ledger(self.purchase_header_id.store_id):
            return sources if sources is not None else self._notice_candidate_sources()
        return self.env['ab_product_source']

    def _notice_source_inventories(self, sources=None, source_domain=None):
        self.ensure_one()
        inventory = self.env['ab_inventory']
        domain = (fields.Domain('source_id', 'in', sources.ids) if sources is not None else
                  fields.Domain('source_id', 'any', source_domain if source_domain is not None else fields.Domain.TRUE))
        store = self.purchase_header_id.store_id
        if self.purchase_header_id:
            self.purchase_header_id.check_access('read')
            domain &= fields.Domain('store_id', '=', store.id)
        result = {}
        having = fields.Domain('qty:sum', '>', 0) if self.notice_type == 'credit_notice' else fields.Domain.TRUE
        groups = inventory._read_group(
            domain & fields.Domain('status', '=', 'pending_main'), ['source_id', 'store_id'], ['id:max'],
            having=having,
        )
        stores = self._notice_allowed_stores(self.env['ab_store'].browse([selected.id for _, selected, _ in groups]))
        move_ids = {}
        for source, selected, move_id in groups:
            if selected in stores and move_id > move_ids.get(source.id, 0):
                move_ids[source.id] = move_id
        result.update({source_id: inventory.browse(move_id) for source_id, move_id in move_ids.items()})
        native_sources = self._notice_native_stock_sources(sources)
        if native_sources:
            native_domain = (fields.Domain('source_id', 'in', native_sources.ids)
                             & fields.Domain('source_id', 'not in', list(result))
                             & fields.Domain('status', '=', 'saved')
                             & fields.Domain('native_source_unit_id', '!=', False))
            movements = inventory.sudo().search(domain & native_domain, order='id')
            result.update({source.id: rows[:1] for source, rows in movements.grouped('source_id').items()})
        return result

    def _notice_allowed_stores(self, stores):
        allowed = self.env['ab_store'].with_context(active_test=False).search(fields.Domain('id', 'in', stores.ids))
        if 'sales_company_id' in self.env['ab_store']._fields:
            allowed_ids = allowed.sudo().filtered(lambda store: store.sales_company_id in self.env.companies).ids
            allowed = allowed.browse(allowed_ids)
        return allowed

    def _notice_source_domain(self):
        self.ensure_one()
        return fields.Domain('purchase_notice_selectable', '=', True)

    def _notice_candidate_sources(self, invoice_only=False):
        domain = self._notice_source_domain()
        if self.purchase_header_id and invoice_only:
            self.purchase_header_id.check_access('read')
            domain &= fields.Domain('id', 'in', self.purchase_header_id.line_ids.source_id.ids)
        return self.env['ab_product_source'].search(
            domain, order='exp_date, id')

    def _notice_availability(self, sources):
        self.ensure_one()
        sources.check_access('read')
        result = {source.id: (0.0, 0.0) for source in sources}
        sources = sources.filtered(
            lambda source: source.product_id and source.uom_id and source._has_purchase_stock_basis())
        if not sources:
            return result
        inventories = self._notice_source_inventories(sources)
        movements = self.env['ab_inventory'].browse([move.id for move in inventories.values()])
        stores = self._notice_allowed_stores(movements.store_id)
        native_sources = self._notice_native_stock_sources(sources)
        unrelated_sources = self._unrelated_notice_sources(sources)
        domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('source_id', 'in', sources.ids)
        stage_domain = fields.Domain('status', 'in', ('saved', 'pending_main', 'pending_store'))
        balances = defaultdict(lambda: defaultdict(float))
        for source, store, status, qty in self.env['ab_inventory']._read_group(
                domain & stage_domain, ['source_id', 'store_id', 'status'], ['qty:sum']):
            balances[(source.id, store.id)][status] = qty
        saved_balances = {}
        if native_sources:
            saved_domain = (domain & fields.Domain('source_id', 'in', native_sources.ids)
                            & fields.Domain('status', '=', 'saved')
                            & fields.Domain('native_source_unit_id', '!=', False))
            saved_balances = {(source.id, store.id): qty for source, store, qty in
                              self.env['ab_inventory']._read_group(
                                  saved_domain, ['source_id', 'store_id'], ['qty:sum'])}
        prior = self.env['ab_purchase_notice_line'].sudo().search(
            fields.Domain('source_id', 'in', sources.ids) & fields.Domain('header_id.status', '=', 'saved')
            & fields.Domain('header_id', 'not in', self.ids if self.ids and isinstance(self.id, int) else []))
        returned = defaultdict(lambda: [0.0, 0.0])
        postings = sources.sudo()._purchase_postings_by_source()
        for line in prior:
            sign = 1 if line.header_id.notice_type == 'credit_notice' else -1
            returned[line.source_id.id][0] += sign * line._notice_billed_quantity(postings)
            returned[line.source_id.id][1] += sign * line.bonus
        for source in sources:
            movement = inventories.get(source.id)
            stages = (balances[(source.id, movement.store_id.id)]
                      if movement and movement.store_id in stores else {})
            physical = (saved_balances.get((source.id, movement.store_id.id), 0)
                        if movement and movement.status == 'saved' and source in native_sources
                        else min(stages.get('pending_main', 0), sum(stages.values())))
            quantity = max(0, source._from_physical(physical))
            bonus = min(quantity, max(0, source.bonus - returned[source.id][1]))
            paid = quantity - bonus
            if source not in unrelated_sources:
                paid = min(paid, max(0, source.qty - returned[source.id][0]))
            result[source.id] = (paid, bonus)
        return result

    def _validate_notice(self):
        self.constrains_ab_purchase_header()
        if any(not isfinite(line.qty) for line in self.line_ids):
            raise ValidationError(_('Notice quantities must be finite.'))
        self._notice_lines_to_post().source_id.check_access('read')
        self._notice_lines_to_post()._check_return_batch_scope()
        lines = super()._validate_notice()
        stores = lines.last_inventory_id.store_id
        stores.check_access('read')
        if stores - self._notice_allowed_stores(stores):
            raise ValidationError(_('The return store must belong to an allowed company.'))
        self._validate_notice_amounts()
        return lines


class NoticeBatchLines(models.Model):
    _inherit = 'ab_purchase_notice_line'

    @api.constrains('header_id', 'source_id')
    def _check_return_batch_scope(self):
        sources = self.source_id
        sources.check_access('read')
        readable = self.env['ab_purchase_line']._read_group(
            fields.Domain('product_id', 'in', sources.product_id.ids), ['product_id'], [])
        products = {product.id for product, in readable}
        for line in self.filtered('source_id'):
            if line.product_id.id not in products:
                raise ValidationError(_(
                    'Batch %(batch)s for %(product)s has no readable purchase line.',
                    batch=line.source_id.id, product=line.product_id.display_name))
        for header in self.header_id:
            header.constrains_ab_purchase_header()

    @api.depends('source_id', 'header_id.notice_type', 'header_id.supplier_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_qty(self):
        for header, lines in self.grouped('header_id').items():
            available = header._notice_availability(lines.source_id) if header else {}
            for line in lines:
                line.available_qty = available.get(line.source_id.id, (0, 0))[0]

    @api.depends('source_id', 'header_id.notice_type', 'header_id.supplier_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_bonus(self):
        for header, lines in self.grouped('header_id').items():
            available = header._notice_availability(lines.source_id) if header else {}
            for line in lines:
                line.available_bonus = int(available.get(line.source_id.id, (0, 0))[1])


class NoticeSelectableSource(models.Model):
    _inherit = 'ab_product_source'

    purchase_notice_selectable = fields.Boolean(
        string='Eligible for Purchase Notice', store=False,
        compute='_compute_purchase_notice_selectable', search='_search_purchase_notice_selectable')

    @api.depends('product_id')
    @api.depends_context('uid')
    def _compute_purchase_notice_selectable(self):
        readable = self.env['ab_purchase_line']._read_group(
            fields.Domain('product_id', 'in', self.product_id.ids), ['product_id'], [])
        products = {product.id for product, in readable}
        for source in self:
            source.purchase_notice_selectable = source.product_id.id in products

    @api.model
    def _search_purchase_notice_selectable(self, operator, value):
        if operator not in ('=', '!=', 'in', 'not in'):
            return NotImplemented
        wanted = set(value) if operator in ('in', 'not in') else {value}
        if operator in ('!=', 'not in'):
            wanted = {True, False} - wanted
        if wanted == {True, False}:
            return fields.Domain.TRUE
        if not wanted:
            return fields.Domain.FALSE
        readable = self.env['ab_purchase_line']._read_group(
            fields.Domain('product_id', '!=', False), ['product_id'], [])
        domain = fields.Domain('product_id', 'in', [product.id for product, in readable])
        return domain if True in wanted else ~domain
