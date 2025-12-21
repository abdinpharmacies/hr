from odoo import api, fields, models, _



class AbSalesD(models.Model):
    _name = 'ab_sales_line'
    _inherit = 'ab_sales_line'


    discount = fields.Float()

    origin = fields.Char(compute='_origin')

    @api.depends('product_id')
    def _auto_price(self):
        for rec in self:
            rec.line_price = rec.product_id.default_price

    @api.depends('product_id')
    def _origin(self):
        for rec in self:
            rec.origin = rec.product_id.origin


