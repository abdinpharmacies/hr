from odoo import fields, models


class CustomerInherit(models.Model):
    _name = 'ab_customer'
    _inherit = 'ab_customer'

    eplus_serial = fields.Integer(string="External Reference", index=True, readonly=True)

    last_update_date = fields.Datetime(index=True, readonly=True)

    eplus_create_date = fields.Datetime(string="External Creation Date")
