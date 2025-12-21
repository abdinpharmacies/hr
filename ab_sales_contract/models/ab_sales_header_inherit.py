from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class ab_sales_header2(models.Model):
    _name = 'ab_sales_header'
    _inherit = 'ab_sales_header'

    contract_id = fields.Many2one('ab_contract')


    discount = fields.Float()
    total_after_discount = fields.Float(compute='_compute_total_after_discount')
    cust_pay = fields.Float(compute='_compute_cust_pay')
    company_pay = fields.Float(compute='_compute_company_pay')
    # has_lines = fields.Boolean(compute='_compute_has_lines', store=True)

    def _compute_total_after_discount(self):
        for rec in self:
            rec.total_after_discount = 0

    @api.depends('total_after_discount', 'total_price', 'customer_id', 'contract_id')
    def _compute_cust_pay(self):
        for record in self:
            contract = record.contract_id
            if contract and contract.paid_amount:
                record.cust_pay = contract.paid_amount or 0.0

            elif contract and contract.paid_percentage:
                paid_percentage = contract.paid_percentage or 0.0

                if contract.discount_percentage_rule == '1':
                    record.cust_pay = record.total_price * (paid_percentage / 100)
                else:
                    record.cust_pay = record.total_bill_after_discount * (paid_percentage / 100)
            else:
                record.cust_pay = 0.0

    def check_total_bill_vs_cust_pay(self):
        for record in self:
            if record.line_ids and record.total_after_discount < record.cust_pay:
                raise ValidationError(_("The total bill after discount cannot be less than the customer's liability."))

    @api.depends('total_after_discount', 'cust_pay')
    def _compute_company_pay(self):
        for rec in self:
            rec.company_pay = rec.total_after_discount - rec.cust_pay


    @api.model
    def create(self, vals):
        record = super(ab_sales_header2, self).create(vals)
        record.check_total_bill_vs_cust_pay()
        return record

    def write(self, vals):
        result = super(ab_sales_header2, self).write(vals)
        self.check_total_bill_vs_cust_pay()
        return result
