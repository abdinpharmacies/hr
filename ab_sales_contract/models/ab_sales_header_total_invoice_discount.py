# -*- coding: utf-8 -*-

from odoo import fields, models


class AbSalesHeaderTotalInvoiceDiscount(models.Model):
    _inherit = "ab_sales_header"

    contract_allow_total_invoice_discount = fields.Boolean(
        related="contract_id.allow_total_invoice_discount",
        readonly=True,
    )
    contract_total_invoice_discount_source = fields.Selection(
        related="contract_id.total_invoice_discount_source",
        readonly=True,
    )
    total_invoice_discount = fields.Float(string="Total Invoice Discount", default=0.0)
