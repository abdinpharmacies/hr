from collections.abc import Set
import re
from math import isfinite

from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


_BATCH_SEARCH_OPERATORS = {'=', 'like', '=like', 'ilike', '=ilike'}


class AbdinProductsSource(models.Model):
    _name = 'ab_product_source'
    _inherit = ['ab_product_template']
    _description = 'Products Source For Purchasing And Opening Balance'
    _rec_name = 'product_id'

    exp_date = fields.Date(
        default=lambda self: self._compute_default_exp_date())
    price = fields.Float(digits=(16, 3), required=True)

    purchase_price = fields.Float(required=True, digits=(16, 3))

    extra_discount_percentage = fields.Float(digits=(5, 3))

    bonus = fields.Integer()

    product_code = fields.Char(related='product_id.code')

    uom_sales_id = fields.Many2one('ab_product_uom', string='Sales Unit', readonly=True, copy=False)
    uom_category_id = fields.Many2one('ab_product_uom_category', string='UoM Category', readonly=True, copy=False)

    taxes_ids = fields.Many2many(comodel_name='ab_taxes', relation='ab_product_source_tax_rel',
                                 column1='source_id', column2='tax_id', string="Taxes", ondelete='restrict',
                                 required=True)

    unit_taxes_value = fields.Float(digits=(10, 3), compute='_compute_unit_taxes_value')

    unit_cost = fields.Float(digits=(16, 3), compute='_compute_unit_cost')

    source_model = fields.Char(index=True)

    @api.model
    def _batch_sales_default_values(self, product, stock_unit):
        unit = product.uom_id
        category = product.uom_category_id
        if (category.active and unit.active and stock_unit.active and unit.category_id == category
                and stock_unit.category_id == category and isfinite(unit.factor) and unit.factor > 0
                and isfinite(stock_unit.factor) and stock_unit.factor > 0):
            return {'uom_sales_id': unit.id, 'uom_category_id': category.id}
        return {'uom_sales_id': False, 'uom_category_id': False}

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['product_id', 'uom_id'])
        prepared = []
        for vals in vals_list:
            if 'uom_sales_id' not in vals and 'uom_category_id' not in vals:
                product = self.env['ab_product'].browse(vals.get('product_id', defaults.get('product_id')))
                unit = self.env['ab_product_uom'].browse(vals.get('uom_id', defaults.get('uom_id')))
                vals = dict(vals, **self._batch_sales_default_values(product, unit))
            prepared.append(vals)
        return super().create(prepared)

    @api.depends('product_id.display_name')
    def _compute_display_name(self):
        super()._compute_display_name()
        for batch in self:
            if batch.id:
                batch.display_name = f"{batch.display_name} [{batch.id}]"

    def _batch_search_id(self, value):
        if not isinstance(value, str):
            return False
        value = value.strip()
        if value.startswith('[') and value.endswith(']'):
            value = value[1:-1]
        if re.fullmatch(r'[0-9]{1,10}', value):
            batch_id = int(value)
            if 0 < batch_id < 2**31:
                return batch_id
        return False

    @api.model
    @api.readonly
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        batch_id = self._batch_search_id(name)
        if not batch_id or operator not in _BATCH_SEARCH_OPERATORS or name.strip().startswith('['):
            return super().name_search(name, domain, operator, limit)
        # Numeric product codes and barcodes still work, but the batch ID comes first.
        exact = super().name_search(f'[{batch_id}]', domain, '=', 1)
        if not exact:
            return super().name_search(name, domain, operator, limit)
        if limit == 1:
            return exact
        remaining = fields.Domain(domain or fields.Domain.TRUE) & fields.Domain('id', '!=', batch_id)
        return exact + super().name_search(name, remaining, operator, limit - 1 if limit else limit)

    @api.model
    def _search_display_name(self, operator, value):
        if operator in ('in', 'not in') and isinstance(value, (list, tuple, Set)):
            domain = fields.Domain.OR(self._search_display_name('=', item) for item in value)
            return ~domain if operator == 'not in' else domain
        positive = {'!=': '=', 'not like': 'like', 'not ilike': 'ilike'}.get(operator)
        if positive:
            return ~self._search_display_name(positive, value)
        if operator not in _BATCH_SEARCH_OPERATORS or not isinstance(value, str) or not value.strip():
            return super()._search_display_name(operator, value)
        term = value.strip()
        batch_id = self._batch_search_id(term)
        batch_domain = fields.Domain('id', '=', batch_id) if batch_id else fields.Domain.FALSE
        if batch_id and term.startswith('['):
            return batch_domain
        match = f'={operator}' if operator in ('like', 'ilike') else operator
        name = re.sub(r'\*|  ', '%', term) + '%' if operator in ('like', 'ilike') else term
        return (
            batch_domain
            | fields.Domain('product_id.name', match, name)
            | fields.Domain('product_id.code', match, term)
            | fields.Domain('product_id.barcode_ids.name', match, term)
        )

    def _compute_unit_cost(self):
        for rec in self:
            discount_percent = rec.extra_discount_percentage / 100
            rec.unit_cost = rec.purchase_price * (1 - discount_percent) + rec.unit_taxes_value

    def _compute_default_exp_date(self):
        return fields.Date.today().replace(day=1, month=6) + relativedelta(years=3)

    @api.constrains('price')
    def constrains_price_cost(self):
        if self.env.context.get('eplus_replication'):
            return
        for rec in self:
            if rec.price < rec.unit_cost:
                raise ValidationError(
                    _(f'{rec.product_id.display_name} -- The cost of the product must be less than the selling price'))

    @api.depends('purchase_price', 'taxes_ids.percentage', 'taxes_ids.apply_on_total', 'extra_discount_percentage')
    def _compute_unit_taxes_value(self):
        for rec in self:
            extra_discount_percentage = rec.extra_discount_percentage / 100
            net_purchase_price = rec.purchase_price * (1 - extra_discount_percentage)

            taxes_on_purchase = sum(net_purchase_price * tax.percentage / 100
                                    for tax in rec.taxes_ids
                                    if not tax.apply_on_total)

            taxes_on_total = sum((net_purchase_price + taxes_on_purchase) * tax.percentage / 100
                                 for tax in rec.taxes_ids
                                 if tax.apply_on_total)

            rec.unit_taxes_value = taxes_on_purchase + taxes_on_total

    def convert_price(self, to_unit):
        self.ensure_one()
        if not self.uom_id or not to_unit or self.uom_id.category_id != to_unit.category_id:
            return 0.0
        return self.price * to_unit.factor / self.uom_id.factor

    def convert_cost(self, to_unit):
        self.ensure_one()
        if not self.uom_id or not to_unit or self.uom_id.category_id != to_unit.category_id:
            return 0.0
        return self.unit_cost * to_unit.factor / self.uom_id.factor
