from decimal import Decimal
import re

from odoo import api, fields, models, _
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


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

    taxes_ids = fields.Many2many(comodel_name='ab_taxes', relation='ab_product_source_tax_rel',
                                 column1='source_id', column2='tax_id', string="Taxes", ondelete='restrict',
                                 required=True)

    unit_taxes_value = fields.Float(digits=(10, 3), compute='_compute_unit_taxes_value')

    unit_cost = fields.Float(digits=(16, 3), compute='_compute_unit_cost')

    source_model = fields.Char(index=True)

    def name_get(self):
        return [(rec.id, f"{rec.product_id.name} [{rec.id}]") for rec in self]

    @api.depends('product_id')
    def _compute_display_name(self):
        """Keep the existing label format on the Odoo 19 display-name API."""
        names = dict(self.name_get())
        for record in self:
            record.display_name = names.get(record.id, False)

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        args = args or []
        # products = self.env['ab_product']
        pattern = r"\*|  "
        new_name = re.sub(pattern, "%", name) + '%'
        domain = [('product_id.name', '=ilike', new_name)] + args
        if name:
            product_ids = self.search(
                ['|', ('product_id.barcode_ids', '=ilike', name), ('product_id.code', '=ilike', name)])
            if product_ids:
                domain = [('product_id.id', 'in', product_ids.ids)] + args
        return (self.with_user(name_get_uid) if name_get_uid else self).search(domain, limit=limit).ids

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Expose the existing search order through the Odoo 19 public API."""
        ids = self._name_search(name, args=domain, operator=operator, limit=limit)
        return [(record.id, record.display_name) for record in self.browse(ids)]

    @api.model
    def _search_display_name(self, operator, value):
        """Keep code/barcode/name matching in relational search domains too."""
        if operator in ('in', 'not in') and isinstance(value, (list, tuple)):
            domain = fields.Domain.OR(self._search_display_name('=', item) for item in value)
            return list(~domain if operator == 'not in' else domain)
        ids = self._name_search(value or '', operator=operator, limit=None)
        return [('id', 'in', ids)]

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
            prepared.append(dict(vals, **self._unit_basis(product, unit)))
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
                updates = dict(vals, **self._unit_basis(product, unit))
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

    def _to_physical(self, quantity):
        self.ensure_one()
        physical = (Decimal(str(quantity)) * Decimal(str(self.basis_unit_factor))
                    * Decimal(str(self.basis_physical_per_box)) / Decimal(str(self.basis_box_factor)))
        if not physical.is_finite() or abs(physical - physical.to_integral_value()) > Decimal('0.00000001'):
            raise ValidationError(_("The purchase quantity must represent whole physical stock units."))
        return int(physical.to_integral_value())

    def _value_in_size(self, value, size):
        self.ensure_one()
        division = {'large': 1, 'medium': self.basis_medium_per_box, 'small': self.basis_physical_per_box}[size]
        return value * self.basis_box_factor / (self.basis_unit_factor * division)

    def convert_price(self, unit_size):
        return self._value_in_size(self.price, unit_size)

    def convert_cost(self, unit_size):
        return self._value_in_size(self.unit_cost, unit_size)
