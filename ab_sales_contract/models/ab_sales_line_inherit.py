from odoo import fields, models


class AbSalesLineContract(models.Model):
    _inherit = "ab_sales_line"

    discount = fields.Float(string="Contract Discount %", readonly=True)

    ab_contract_discount_source = fields.Selection(
        selection=[
            ("rule", "Contract Rule"),
            ("origin", "Contract Origin Default"),
            ("none", "No Discount"),
            ("promotion", "Promotion"),
        ],
        string="Discount Source",
        readonly=True,
    )

    ab_contract_copay_mode = fields.Selection(
        selection=[
            ("before_discount", "Copay Before Discount"),
            ("after_discount", "Copay After Discount"),
        ],
        string="Copay Mode",
        readonly=True,
    )
    ab_contract_copay_percent = fields.Float(string="Copay %", readonly=True)

    ab_contract_gross_amount = fields.Float(string="Gross Amount", readonly=True)
    ab_contract_discount_amount = fields.Float(string="Discount Amount", readonly=True)
    ab_contract_net_amount = fields.Float(string="Net Amount", readonly=True)
    ab_customer_amount = fields.Float(string="Customer Amount", readonly=True)
    ab_company_amount = fields.Float(string="Company Amount", readonly=True)
