from collections.abc import Set
from decimal import ROUND_FLOOR, Decimal
import re
from math import isfinite

from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


_PURCHASE_PACKAGE_BANDS = {
    2: (Decimal('0.49'), Decimal('0.51')),
    3: (Decimal('0.32'), Decimal('0.34')),
    4: (Decimal('0.24'), Decimal('0.26')),
    5: (Decimal('0.20'), Decimal('0.21')),
    6: (Decimal('0.17'), Decimal('0.18')),
    7: (Decimal('0.14'), Decimal('0.15')),
    8: (Decimal('0.13'), Decimal('0.14')),
}
_STOCK_COUNT_TOLERANCE = Decimal('0.00000001')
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

    @api.depends('purchase_price', 'extra_discount_percentage', 'unit_taxes_value')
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

    # These ratios describe this batch for its whole lifetime, including later returns.
    basis_box_factor = fields.Float(readonly=True, copy=False, digits=(24, 12))
    basis_unit_factor = fields.Float(readonly=True, copy=False, digits=(24, 12))
    basis_physical_per_box = fields.Float(readonly=True, copy=False, digits=(24, 12))
    basis_medium_per_box = fields.Float(readonly=True, copy=False, digits=(24, 12))
    recorded_unit_name = fields.Char(readonly=True, copy=False)

    _basis_fields = frozenset({'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box',
                               'basis_medium_per_box', 'recorded_unit_name'})

    @api.model
    def _batch_box_unit(self, product):
        units = product.uom_category_id.uom_ids.filtered('active')
        box = units.filtered(lambda unit: unit.name == 'BOX') or units.sorted('factor', reverse=True)[:1]
        if len(box) != 1:
            raise ValidationError(_("The unit of measure must be one of the product's units of measure."))
        return box

    @api.model
    def _unit_basis(self, product, unit):
        box = self._batch_box_unit(product)
        if unit not in product.uom_ids:
            raise ValidationError(_("The unit of measure must be one of the product's units of measure."))
        return {
            'basis_box_factor': box.factor,
            'basis_unit_factor': unit.factor,
            'basis_physical_per_box': box.factor / product.unit_s_id.factor,
            'basis_medium_per_box': box.factor / (product.unit_m_id or product.unit_s_id).factor,
            'recorded_unit_name': unit.display_name,
        }

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['product_id', 'uom_id'])
        prepared = []
        for vals in vals_list:
            product = self.env['ab_product'].browse(vals.get('product_id', defaults.get('product_id')))
            unit = self.env['ab_product_uom'].browse(vals.get('uom_id', defaults.get('uom_id')))
            prepared.append(dict(vals, **self._unit_basis(product, unit),
                                 **self._batch_sales_default_values(product, unit)))
        return super().create(prepared)

    def write(self, vals):
        if self._basis_fields.intersection(vals):
            raise ValidationError(_("The recorded batch conversion cannot be changed."))
        if not {'uom_id', 'product_id'}.intersection(vals):
            return super().write(vals)
        for source in self:
            product = self.env['ab_product'].browse(vals.get('product_id', source.product_id.id))
            unit = self.env['ab_product_uom'].browse(vals.get('uom_id', source.uom_id.id))
            updates = vals
            if product != source.product_id:
                updates = dict(vals, **self._unit_basis(product, unit),
                               **self._batch_sales_default_values(product, unit))
            elif unit != source.uom_id:
                # A draft may change its document unit. Its physical pieces per box stay fixed.
                basis = self._unit_basis(product, unit)
                factor = basis['basis_unit_factor'] * source.basis_box_factor / basis['basis_box_factor']
                updates = dict(vals, basis_unit_factor=factor, recorded_unit_name=basis['recorded_unit_name'])
            super(AbdinProductsSource, source).write(updates)
        return True

    @api.depends('qty', 'basis_box_factor', 'basis_unit_factor')
    def _compute_qty_large(self):
        for source in self:
            source.qty_large = (source.qty * source.basis_unit_factor / source.basis_box_factor
                                if source.basis_box_factor else 0.0)

    def _from_physical(self, quantity):
        self.ensure_one()
        if not quantity:
            return 0.0
        return quantity * self.basis_box_factor / (self.basis_physical_per_box * self.basis_unit_factor)

    def _physical_quantity(self, quantity):
        self.ensure_one()
        return (Decimal(str(quantity)) * Decimal(str(self.basis_unit_factor))
                * Decimal(str(self.basis_physical_per_box)) / Decimal(str(self.basis_box_factor)))

    def _to_physical(self, quantity):
        physical = self._physical_quantity(quantity)
        if not physical.is_finite() or abs(physical - physical.to_integral_value()) > _STOCK_COUNT_TOLERANCE:
            raise ValidationError(_("The purchase quantity must represent whole physical stock units."))
        return int(physical.to_integral_value())

    def _purchase_fraction_stock_counts(self):
        """Return all whole stock counts allowed for the paid document quantity."""
        self.ensure_one()
        entered = Decimal(str(self.qty))
        basis = tuple(Decimal(str(value)) for value in (
            self.basis_box_factor, self.basis_unit_factor, self.basis_physical_per_box,
        ))
        if (not entered.is_finite() or entered <= 0
                or not all(value.is_finite() and value > 0 for value in basis)):
            return set()
        packages = entered.to_integral_value(rounding=ROUND_FLOOR)
        fraction = entered - packages
        if not fraction:
            return set()
        box, unit, stock = basis
        stock_per_unit = unit * stock / box
        packaged_stock = packages * stock_per_unit
        packaged_whole = packaged_stock.to_integral_value()
        if abs(packaged_stock - packaged_whole) > _STOCK_COUNT_TOLERANCE:
            return set()

        counts = set()
        for denominator, (low, high) in _PURCHASE_PACKAGE_BANDS.items():
            # Exact 1/6 and 1/8 also work, even though their bands start above them.
            if not low <= fraction <= high and abs(fraction * denominator - 1) > _STOCK_COUNT_TOLERANCE:
                continue
            fractional_stock = stock_per_unit / denominator
            fractional_whole = fractional_stock.to_integral_value()
            if fractional_whole >= 1 and abs(fractional_stock - fractional_whole) <= _STOCK_COUNT_TOLERANCE:
                counts.add(int(packaged_whole + fractional_whole))
        return counts

    def _posted_purchase_alias_paid_pieces(self, posted_pieces):
        counts = self._purchase_fraction_stock_counts()
        if not counts:
            return None
        # Posted stock determines the interpretation of a historical receipt.
        # Never reinterpret it using a newer submission rule or live UoM settings.
        paid = posted_pieces - self._to_physical(self.bonus)
        if paid in counts and abs(self._physical_quantity(self.qty) - int(paid)) > _STOCK_COUNT_TOLERANCE:
            return int(paid)
        return None

    def _value_in_size(self, value, size):
        self.ensure_one()
        division = {'large': 1, 'medium': self.basis_medium_per_box, 'small': self.basis_physical_per_box}[size]
        return value * self.basis_box_factor / (self.basis_unit_factor * division)

    def convert_price(self, unit_size):
        return self._value_in_size(self.price, unit_size)

    def convert_cost(self, unit_size):
        return self._value_in_size(self.unit_cost, unit_size)
