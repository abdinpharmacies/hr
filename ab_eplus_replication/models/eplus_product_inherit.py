from odoo import api, fields, models, _


class ProductInherit(models.Model):
    _name = 'ab_product'
    _inherit = 'ab_product'

    eplus_serial = fields.Integer(index=True)

    last_update_date = fields.Datetime(index=True)

    eplus_create_date = fields.Datetime(index=True)

    _ab_product_eplus_serial_unique = models.Constraint('unique(eplus_serial)', 'ePlus Serial CAN NOT BE DUPLICATED!')

class ProductCardInherit(models.Model):
    _name = 'ab_product_card'
    _inherit = 'ab_product_card'

    eplus_serial = fields.Integer(index=True)
    last_update_date = fields.Datetime(index=True)

    locals()['__unique'] = models.Constraint('unique(eplus_serial)', 'ePlus Serial CAN NOT BE DUPLICATED!')
