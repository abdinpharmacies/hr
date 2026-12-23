from odoo import api, fields, models
from odoo.exceptions import ValidationError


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

    def write(self, vals):
        unit_fields = {'uom_category_id', 'uom_id', 'uom_pur_id', 'u_s_num', 'u_s_name'}.intersection(vals)
        if unit_fields and self:
            self.check_access('write')
            changes_unit = self.filtered(lambda product: any(
                product._fields[name].convert_to_cache(vals[name], product)
                != product._fields[name].convert_to_cache(product[name], product)
                for name in unit_fields
            ))
            if changes_unit._with_product_source():
                raise ValidationError(self.env._(
                    'Units of measure cannot be changed because this product has a product source.'
                ))
        return super().write(vals)

    @api.model
    def _get_uom_sync_products(self):
        products = super()._get_uom_sync_products()
        return products - products._with_product_source()
