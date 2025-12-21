# -*- coding: utf-8 -*-


from odoo import models, fields, api


class CustomerContracts(models.Model):
    _name = 'ab_contract'
    _description = 'ab_contract'

    customer_id = fields.Many2one('ab_customer')
    customer_type = fields.Selection(related='customer_id.customer_type')
    name = fields.Char()
    max_bill_value = fields.Float()
    paid_percentage = fields.Float()
    paid_amount = fields.Float()
    discount_percentage_rule = fields.Selection(
        [('0', 'Person'), ('1', 'Company'), ('2', 'All')], default='1')
    # extra_discount = fields.Integer()
    # contract_pay=fields.Float()
    active = fields.Boolean(default=True)
    local_product_discount = fields.Float()
    imported_product_discount = fields.Float()
    local_made_product_discount = fields.Float()
    special_import_product_discount = fields.Float()
    investment_product_discount = fields.Float()
    other_product_discount = fields.Float()

    @api.model
    def _name_search(self, name, args=None, operator='ilike', limit=100, name_get_uid=None):
        args = args or []
        if name:
            args = [('name', operator, name),
                    ] + args
        return self._search(args, limit=limit, access_rights_uid=name_get_uid)
