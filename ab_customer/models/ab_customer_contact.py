from odoo import api, fields, models
from odoo.tools.translate import _


class AbCustomerContact(models.Model):
    _name = 'ab_customer_contact'
    _description = 'ab_customer_contact'

    customer_id = fields.Many2one('ab_customer', index=True, required=True)
    name = fields.Char(required=True, string="phone/address")
    contact_type = fields.Selection(
        selection=[('phone', 'Phone'),
                   ('address', 'Address'),
                   ], )
    contact_way_ids = fields.Many2many(
        comodel_name='ab_customer_contact_way',
        relation='ab_customer_contact_contact_way_rel',
        column1='contact_id',
        column2='way_id',
        string='Contact Ways')


class AbCustomerContactWay(models.Model):
    _name = 'ab_customer_contact_way'
    _description = 'ab_customer_contact_way'

    name = fields.Char(required=True)
