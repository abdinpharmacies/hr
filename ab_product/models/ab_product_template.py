from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AbdinProductTemplate(models.AbstractModel):
    _name = 'ab_product_template'
    _description = 'Abdin Product Template'

    product_id = fields.Many2one('ab_product', required=True, index=True)
    qty = fields.Float(required=True, string='Quantity', default=1)
    uom_id = fields.Many2one('ab_product_uom', required=True, index=True)
    product_unit_category_id = fields.Many2one(related='product_id.uom_category_id')
    qty_large = fields.Float(compute='_compute_qty_large')
    product_uom_ids = fields.Many2many(related='product_id.uom_ids')

    @api.depends('qty', 'uom_id.factor', 'product_id.unit_l_id.factor')
    def _compute_qty_large(self):
        for rec in self:
            large = rec.product_id.unit_l_id
            rec.qty_large = rec.uom_id.convert_qty(rec.qty, large) if rec.uom_id and large else 0

    @api.constrains('product_id', 'uom_id')
    def _check_product_unit(self):
        for rec in self:
            if rec.uom_id and rec.uom_id not in rec.product_id.uom_ids:
                raise ValidationError(_("The unit of measure must be one of the product's units of measure."))
