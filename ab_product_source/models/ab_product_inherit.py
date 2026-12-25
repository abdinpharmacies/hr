from odoo import api, fields, models
from odoo.exceptions import ValidationError


_SOURCE_UOM_EDITOR_ID = 2
_DEFAULT_UNIT_FIELDS = {'uom_category_id', 'uom_id', 'uom_pur_id'}
_LEGACY_UNIT_FIELDS = {'u_s_num', 'u_s_name'}


class AbProduct(models.Model):
    _inherit = 'ab_product'

    has_product_source = fields.Boolean(
        string='Has Product Source',
        compute='_compute_has_product_source',
    )

    def _with_product_source(self):
        if not self:
            return self
        # The lock must also work for product editors without access to batches.
        sources = self.env['ab_product_source'].sudo().with_context(active_test=False)
        groups = sources._read_group(fields.Domain('product_id', 'in', self.ids), ['product_id'])
        return self.browse([product.id for (product,) in groups])

    def _compute_has_product_source(self):
        sourced_ids = set(self._origin._with_product_source().ids)
        for product in self:
            product.has_product_source = product._origin.id in sourced_ids

    @api.model
    def _active_category_units(self, category):
        return category.uom_ids.filtered('active') if category and category.active else self.env['ab_product_uom']

    @api.model
    def _default_sales_unit(self, units):
        boxes = units.filtered(lambda unit: unit.name == 'BOX')
        return (boxes or units).sorted(lambda unit: (-unit.factor, unit.id))[:1]

    @api.onchange('uom_category_id')
    def _onchange_uom_category_defaults(self):
        for product in self:
            units = product._active_category_units(product.uom_category_id)
            if product.uom_id not in units:
                product.uom_id = product._default_sales_unit(units)
            if product.uom_pur_id not in units:
                product.uom_pur_id = False

    @api.constrains('uom_category_id', 'uom_id', 'uom_pur_id')
    def _check_default_unit_category(self):
        for product in self:
            category = product.uom_category_id
            defaults = product.uom_id | product.uom_pur_id
            if (category and not category.active) or defaults - product._active_category_units(category):
                raise ValidationError(self.env._(
                    'Default sales and purchase units must be active and belong to the product’s unit of measure category.'
                ))

    def write(self, vals):
        unit_fields = (_DEFAULT_UNIT_FIELDS | _LEGACY_UNIT_FIELDS).intersection(vals)
        if not unit_fields or not self:
            return super().write(vals)
        self.check_access('write')
        locked = unit_fields if self.env.uid != _SOURCE_UOM_EDITOR_ID else unit_fields & _LEGACY_UNIT_FIELDS
        if locked:
            locked_changes = self.filtered(lambda product: any(
                product._fields[name].convert_to_cache(vals[name], product)
                != product._fields[name].convert_to_cache(product[name], product)
                for name in locked
            ))
            if locked_changes._with_product_source():
                raise ValidationError(self.env._(
                    'Units of measure cannot be changed because this product has a product source.'
                ))

        if 'uom_category_id' not in vals:
            return super().write(vals)
        category_id = self._fields['uom_category_id'].convert_to_cache(vals['uom_category_id'], self)
        changed = self.filtered(lambda product: product.uom_category_id.id != (category_id or False))
        if not changed:
            return super().write(vals)
        units = self._active_category_units(self.env['ab_product_uom_category'].browse(category_id))
        updated = dict(vals)
        if not updated.get('uom_id'):
            updated['uom_id'] = self._default_sales_unit(units).id or False
        clear_purchase = self.browse() if 'uom_pur_id' in updated else changed.filtered(
            lambda product: product.uom_pur_id and product.uom_pur_id not in units
        )
        for records, changes in (
            (self - changed, vals),
            (changed - clear_purchase, updated),
            (clear_purchase, dict(updated, uom_pur_id=False)),
        ):
            if records:
                super(AbProduct, records).write(changes)
        return True

    @api.model
    def _get_uom_sync_products(self):
        products = super()._get_uom_sync_products()
        return products - products._with_product_source()
