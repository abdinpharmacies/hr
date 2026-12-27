from collections import defaultdict
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class NoticeBatches(models.Model):
    _inherit = 'ab_purchase_notice_header'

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
        if 'active' in vals:
            self.check_access('write')
            changing = self.filtered(lambda row: row.active != bool(vals['active']))
            self._lock_submission_rows(changing)
            moved = self.env['ab_inventory'].sudo().search_count(
                fields.Domain('model_ref', '=', 'ab_purchase_notice_line')
                & fields.Domain('res_id', 'in', changing.line_ids.ids))
            if moved or any(row.status != 'pending' or row.sudo().je_header_id.is_posted for row in changing):
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
        if {'store_id', 'purchase_header_id'} & vals.keys():
            for record in self:
                changed = (vals.get('store_id', record.store_id.id) != record.store_id.id
                           or vals.get('purchase_header_id', record.purchase_header_id.id) != record.purchase_header_id.id)
                if changed and (record.status != 'pending' or record.line_ids):
                    raise ValidationError(_('Remove draft lines before changing the store or invoice.'))
        return super().write(vals)

    @api.constrains('purchase_header_id', 'supplier_id')
    def _check_linked_invoice_scope(self):
        self.constrains_ab_purchase_header()

    def _notice_source_inventories(self, sources=None, source_domain=None):
        self.ensure_one()
        inventory = self.env['ab_inventory']
        domain = (fields.Domain('source_id', 'in', sources.ids) if sources is not None else
                  fields.Domain('source_id', 'any', source_domain if source_domain is not None else fields.Domain.TRUE))
        store = self.purchase_header_id.store_id
        if self.purchase_header_id:
            self.purchase_header_id.check_access('read')
            domain &= fields.Domain('store_id', '=', store.id)
        if self.env['ab_purchase_header']._uses_store_ledger(store):
            domain &= (fields.Domain('status', '=', 'saved')
                       & fields.Domain('native_source_unit_id', '!=', False)
                       & fields.Domain('model_ref', '=', 'ab_purchase_line'))
            movements = inventory.sudo().search(domain)
            return {source.id: rows[:1] for source, rows in movements.grouped('source_id').items()}
        groups = inventory._read_group(domain & fields.Domain('status', '=', 'pending_main'),
                                       ['source_id'], ['id:max'])
        movements = inventory.browse([move_id for source, move_id in groups])
        by_id = {move.id: move for move in movements}
        return {source.id: by_id[move_id] for source, move_id in groups}

    def _notice_allowed_stores(self, stores):
        allowed = self.env['ab_store'].with_context(active_test=False).search(fields.Domain('id', 'in', stores.ids))
        if 'sales_company_id' in self.env['ab_store']._fields:
            allowed_ids = allowed.sudo().filtered(lambda store: store.sales_company_id in self.env.companies).ids
            allowed = allowed.browse(allowed_ids)
        return allowed

    def _notice_candidate_sources(self, query=''):
        self.ensure_one()
        domain = (fields.Domain('product_id', '!=', False) & fields.Domain('uom_id', '!=', False)
                  & fields.Domain('basis_box_factor', '>', 0) & fields.Domain('basis_unit_factor', '>', 0)
                  & fields.Domain('basis_physical_per_box', '>', 0))
        if self.purchase_header_id:
            self.purchase_header_id.check_access('read')
            domain &= fields.Domain('id', 'in', self.purchase_header_id.line_ids.source_id.ids)
        if query:
            batch_id = self.env['ab_product_source']._batch_search_id(query)
            batch_domain = fields.Domain('id', '=', batch_id) if batch_id else fields.Domain.FALSE
            domain &= (batch_domain if batch_id and query.startswith('[') else
                       batch_domain | fields.Domain('product_id.code', 'ilike', query))
        inventories = self._notice_source_inventories(source_domain=domain)
        return self.env['ab_product_source'].search(
            domain & fields.Domain('id', 'in', list(inventories)), order='exp_date, id')

    def _notice_availability(self, sources):
        self.ensure_one()
        sources.check_access('read')
        inventories = self._notice_source_inventories(sources)
        movements = self.env['ab_inventory'].browse([move.id for move in inventories.values()])
        stores = self._notice_allowed_stores(movements.store_id)
        native = self.env['ab_purchase_header']._uses_store_ledger(self.purchase_header_id.store_id)
        domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('source_id', 'in', sources.ids)
        if native:
            domain &= fields.Domain('status', '=', 'saved') & fields.Domain('native_source_unit_id', '!=', False)
        balances = defaultdict(lambda: defaultdict(float))
        for source, store, status, qty in self.env['ab_inventory']._read_group(
                domain, ['source_id', 'store_id', 'status'], ['qty:sum']):
            balances[(source.id, store.id)][status] = qty
        prior = self.env['ab_purchase_notice_line'].sudo().search(
            fields.Domain('source_id', 'in', sources.ids) & fields.Domain('header_id.status', '=', 'saved')
            & fields.Domain('header_id', 'not in', self.ids if self.ids and isinstance(self.id, int) else []))
        returned = defaultdict(lambda: [0.0, 0.0])
        postings = sources.sudo()._purchase_postings_by_source()
        for line in prior:
            sign = 1 if line.header_id.notice_type == 'credit_notice' else -1
            returned[line.source_id.id][0] += sign * line._notice_billed_quantity(postings)
            returned[line.source_id.id][1] += sign * line.bonus
        result = {}
        for source in sources:
            movement = inventories.get(source.id)
            stages = (balances[(source.id, movement.store_id.id)]
                      if movement and movement.store_id in stores else {})
            physical = stages.get('saved', 0) if native else min(stages.get('pending_main', 0), sum(stages.values()))
            quantity = max(0, source._from_physical(physical))
            bonus = min(quantity, max(0, source.bonus - returned[source.id][1]))
            paid = min(max(0, quantity - bonus), max(0, source.qty - returned[source.id][0]))
            result[source.id] = (paid, bonus)
        return result

    @api.model
    def get_return_batch_candidates(self, query='', invoice_id=False, exclude_ids=None, offset=0):
        self.check_access('create')
        if (type(offset) is not int or offset < 0 or offset > 100000
                or (invoice_id and type(invoice_id) is not int)):
            raise ValidationError(_('Invalid batch search request.'))
        invoice = self.env['ab_purchase_header'].browse(invoice_id).exists()
        if invoice:
            invoice.check_access('read')
        notice = self.new({'purchase_header_id': invoice.id})
        query = str(query or '').strip()[:200]
        sources = notice._notice_candidate_sources(query)
        available = notice._notice_availability(sources)
        excluded = set(exclude_ids or [])
        eligible = sources.filtered(lambda source: source.id not in excluded and sum(available[source.id]) > 0)
        batch_id = self.env['ab_product_source']._batch_search_id(query)
        if batch_id in eligible.ids:
            exact = eligible.filtered(lambda source: source.id == batch_id)
            eligible = exact | (eligible - exact)
        selected = eligible[offset:offset + 40]
        origins = self.env['ab_purchase_line'].search(fields.Domain('source_id', 'in', selected.ids))
        by_source = origins.grouped('source_id')
        opening_sources = self.env['ab_inventory']._read_group(
            fields.Domain('source_id', 'in', selected.ids)
            & fields.Domain('model_ref', '=', 'ab_purchase_ob_line'), ['source_id'])
        opening_ids = {source.id for (source,) in opening_sources}
        rows = []
        for source in selected:
            origin = by_source.get(source, self.env['ab_purchase_line'])
            rows.append(dict(source_id=source.id, label=source.display_name,
                batch_number=source.id,
                product_code=source.product_id.code, expiry=str(source.exp_date or ''),
                unit=source.uom_id.display_name, price=source.price, cost=source.unit_cost,
                available_qty=available[source.id][0], available_bonus=available[source.id][1],
                origin=(', '.join(origin.header_id.mapped('doc_code'))
                        or (_('Opening Balance') if source.id in opening_ids else _('Stock Source'))),
                supplier=', '.join(origin.header_id.supplier_id.mapped('name'))))
        return {'rows': rows, 'has_more': len(eligible) > offset + 40}

    def _validate_notice(self):
        self.constrains_ab_purchase_header()
        if any(not isfinite(line.qty) for line in self.line_ids):
            raise ValidationError(_('Notice quantities must be finite.'))
        lines = super()._validate_notice()
        stores = lines.last_inventory_id.store_id
        stores.check_access('read')
        if stores - self._notice_allowed_stores(stores):
            raise ValidationError(_('The return store must belong to an allowed company.'))
        return lines


class NoticeBatchLines(models.Model):
    _inherit = 'ab_purchase_notice_line'

    @api.constrains('header_id', 'source_id')
    def _check_return_batch_scope(self):
        for header in self.header_id:
            header.constrains_ab_purchase_header()

    @api.depends('source_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_qty(self):
        for header, lines in self.grouped('header_id').items():
            available = header._notice_availability(lines.source_id) if header else {}
            for line in lines:
                line.available_qty = available.get(line.source_id.id, (0, 0))[0]

    @api.depends('source_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_bonus(self):
        for header, lines in self.grouped('header_id').items():
            available = header._notice_availability(lines.source_id) if header else {}
            for line in lines:
                line.available_bonus = int(available.get(line.source_id.id, (0, 0))[1])
