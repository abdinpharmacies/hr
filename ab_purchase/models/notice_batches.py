from collections import defaultdict
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PurchaseBatchSource(models.Model):
    _inherit = 'ab_product_source'

    batch_number = fields.Char(string='Batch Number', index=True)


class NoticeBatches(models.Model):
    _inherit = 'ab_purchase_notice_header'

    def _check_notice_store(self):
        self.ensure_one()
        store = self.store_id or self.purchase_header_id.store_id
        if not store or not store.active:
            raise ValidationError(_('Select an active store before choosing return batches.'))
        store.check_access('read')
        if 'sales_company_id' in store._fields and store.sudo().sales_company_id not in self.env.companies:
            raise ValidationError(_('The return store must belong to an allowed company.'))
        if self.purchase_header_id and store != self.purchase_header_id.store_id:
            raise ValidationError(_('The notice store must match the purchase invoice store.'))
        return store

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        defaults = self.default_get(['store_id', 'purchase_header_id'])
        for values in vals_list:
            values = dict(values)
            invoice = self.env['ab_purchase_header'].browse(
                values.get('purchase_header_id', defaults.get('purchase_header_id'))).exists()
            if invoice:
                invoice.check_access('read')
                if not values.get('store_id'):
                    values['store_id'] = invoice.store_id.id
            values.setdefault('store_id', defaults.get('store_id'))
            if not values.get('store_id'):
                raise ValidationError(_('Select an active store before choosing return batches.'))
            if values.get('active') is False and values.get('status', 'pending') != 'pending':
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
            prepared.append(values)
        records = super().create(prepared)
        for record in records:
            record._check_notice_store()
            if not record.active and (record.status != 'pending' or record.sudo().je_header_id.is_posted):
                raise ValidationError(_('Only unsubmitted notices without stock movements can be archived or restored.'))
        return records

    def write(self, vals):
        vals = dict(vals)
        if (vals.get('purchase_header_id') and 'store_id' not in vals
                and any(record.purchase_header_id.id != vals['purchase_header_id'] for record in self)):
            invoice = self.env['ab_purchase_header'].browse(vals['purchase_header_id'])
            invoice.check_access('read')
            vals['store_id'] = invoice.store_id.id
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
        result = super().write(vals)
        if {'store_id', 'purchase_header_id', 'line_ids'} & vals.keys():
            for record in self:
                record._check_notice_store()
        return result

    @api.constrains('store_id', 'purchase_header_id', 'supplier_id')
    def _check_linked_invoice_scope(self):
        for record in self:
            if record.purchase_header_id:
                record._check_notice_store()
                if record.supplier_id != record.purchase_header_id.supplier_id:
                    raise ValidationError(_('Invoice supplier is not same as Notice Supplier!'))

    def _notice_candidate_sources(self, query=''):
        store = self._check_notice_store()
        domain = (fields.Domain('product_id', '!=', False) & fields.Domain('uom_id', '!=', False)
                  & fields.Domain('basis_box_factor', '>', 0) & fields.Domain('basis_unit_factor', '>', 0)
                  & fields.Domain('basis_physical_per_box', '>', 0))
        if self.purchase_header_id:
            self.purchase_header_id.check_access('read')
            domain &= fields.Domain('id', 'in', self.purchase_header_id.line_ids.source_id.ids)
        movement_domain = fields.Domain('store_id', '=', store.id) & fields.Domain('source_id', '!=', False)
        native = self.env['ab_purchase_header']._uses_store_ledger(store)
        if native:
            movement_domain &= fields.Domain('status', '=', 'saved') & fields.Domain('native_source_unit_id', '!=', False)
        groups = self.env['ab_inventory']._read_group(movement_domain, ['source_id'], ['qty:sum'])
        source_ids = {source.id for source, qty in groups if qty > 0}
        if native:
            origins = self.env['ab_inventory']._read_group(
                movement_domain & fields.Domain('model_ref', '=', 'ab_purchase_line'), ['source_id'])
            source_ids &= {source.id for (source,) in origins}
        domain &= fields.Domain('id', 'in', sorted(source_ids))
        if query:
            domain &= (fields.Domain('batch_number', 'ilike', query)
                       | fields.Domain('product_id.code', 'ilike', query))
        return self.env['ab_product_source'].search(domain, order='exp_date, id')

    def _notice_availability(self, sources):
        store = self._check_notice_store()
        sources.check_access('read')
        native = self.env['ab_purchase_header']._uses_store_ledger(store)
        domain = fields.Domain('store_id', '=', store.id) & fields.Domain('source_id', 'in', sources.ids)
        if native:
            domain &= fields.Domain('status', '=', 'saved') & fields.Domain('native_source_unit_id', '!=', False)
        balances = defaultdict(lambda: defaultdict(float))
        for source, status, qty in self.env['ab_inventory']._read_group(domain, ['source_id', 'status'], ['qty:sum']):
            balances[source.id][status] = qty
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
            stages = balances[source.id]
            physical = stages['saved'] if native else min(stages['pending_main'], sum(stages.values()))
            quantity = max(0, source._from_physical(physical))
            bonus = min(quantity, max(0, source.bonus - returned[source.id][1]))
            paid = min(max(0, quantity - bonus), max(0, source.qty - returned[source.id][0]))
            result[source.id] = (paid, bonus)
        return result

    @api.model
    def get_return_batch_candidates(self, store_id, query='', invoice_id=False, exclude_ids=None, offset=0):
        self.check_access('create')
        if type(store_id) is not int or type(offset) is not int or offset < 0 or offset > 100000:
            raise ValidationError(_('Invalid batch search request.'))
        invoice = self.env['ab_purchase_header'].browse(invoice_id).exists()
        if invoice:
            invoice.check_access('read')
        notice = self.new({'store_id': store_id, 'purchase_header_id': invoice.id})
        sources = notice._notice_candidate_sources(str(query or '').strip()[:200])
        available = notice._notice_availability(sources)
        excluded = set(exclude_ids or [])
        eligible = sources.filtered(lambda source: source.id not in excluded and sum(available[source.id]) > 0)
        selected = eligible[offset:offset + 40]
        origins = self.env['ab_purchase_line'].search(fields.Domain('source_id', 'in', selected.ids))
        by_source = origins.grouped('source_id')
        opening_sources = self.env['ab_inventory']._read_group(
            fields.Domain('source_id', 'in', selected.ids)
            & fields.Domain('store_id', '=', store_id)
            & fields.Domain('model_ref', '=', 'ab_purchase_ob_line'), ['source_id'])
        opening_ids = {source.id for (source,) in opening_sources}
        rows = []
        for source in selected:
            origin = by_source.get(source, self.env['ab_purchase_line'])
            rows.append(dict(source_id=source.id, label=source.product_id.display_name,
                batch_number=source.batch_number or '',
                product_code=source.product_id.code, expiry=str(source.exp_date or ''),
                unit=source.uom_id.display_name, price=source.price, cost=source.unit_cost,
                available_qty=available[source.id][0], available_bonus=available[source.id][1],
                origin=(', '.join(origin.header_id.mapped('doc_code'))
                        or (_('Opening Balance') if source.id in opening_ids else _('Stock Source'))),
                supplier=', '.join(origin.header_id.supplier_id.mapped('name'))))
        return {'rows': rows, 'has_more': len(eligible) > offset + 40}

    def _validate_notice(self):
        self._check_notice_store()
        self.constrains_ab_purchase_header()
        if any(not isfinite(line.qty) for line in self.line_ids):
            raise ValidationError(_('Notice quantities must be finite.'))
        return super()._validate_notice()


class NoticeBatchLines(models.Model):
    _inherit = 'ab_purchase_notice_line'

    batch_number = fields.Char(related='source_id.batch_number', readonly=True)

    @api.constrains('header_id', 'source_id')
    def _check_return_batch_scope(self):
        for header in self.header_id:
            header._check_notice_store()
            header.constrains_ab_purchase_header()

    @api.depends('source_id', 'header_id.store_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_qty(self):
        for header, lines in self.grouped('header_id').items():
            available = (header._notice_availability(lines.source_id)
                         if header.store_id or header.purchase_header_id.store_id else {})
            for line in lines:
                line.available_qty = available.get(line.source_id.id, (0, 0))[0]

    @api.depends('source_id', 'header_id.store_id', 'header_id.purchase_header_id')
    def _compute_invoice_available_bonus(self):
        for header, lines in self.grouped('header_id').items():
            available = (header._notice_availability(lines.source_id)
                         if header.store_id or header.purchase_header_id.store_id else {})
            for line in lines:
                line.available_bonus = int(available.get(line.source_id.id, (0, 0))[1])
