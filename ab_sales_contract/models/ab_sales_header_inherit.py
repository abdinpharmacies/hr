from odoo import fields, models


class AbSalesHeaderContract(models.Model):
    _inherit = "ab_sales_header"

    contract_id = fields.Many2one("ab_contract", string="Contract")
    contract_promotion_pricing = fields.Boolean(
        string="Contract Promotion Pricing", readonly=True, copy=False,
    )
    contract_promotion_customer_pays = fields.Boolean(
        string="Contract Promotion Customer Pays", readonly=True, copy=False,
    )

    discount = fields.Float(
        string="Total Discount",
        store=True,
        readonly=True,
    )
    total_after_discount = fields.Float(
        string="Total After Discount",
        store=True,
        readonly=True,
    )
    cust_pay = fields.Float(
        string="Customer Pay",
        readonly=True,
    )
    company_pay = fields.Float(
        string="Company Pay",
        readonly=True,
    )
