from odoo import api, fields, models
from odoo.tools.translate import _


class AbdinProductBarcode(models.Model):
    _name = 'ab_product_barcode'
    _description = 'Abdin Product Barcode'

    name = fields.Char(required=False, index=True)
    product_ids = fields.Many2many(comodel_name='ab_product',
                                   relation='ab_product_barcode_rel',
                                   column2='product_id',
                                   column1='barcode_id')

    eplus_serial = fields.Integer(string="External Reference", index=True)

    last_update_date = fields.Datetime(index=True)
