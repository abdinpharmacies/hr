from odoo import fields, models


class OpeningBalanceSource(models.Model):
    _inherit = 'ab_product_source'

    opening_balance_line_ids = fields.One2many('ab_purchase_ob_line', 'source_id', string='Opening Balance Lines')
