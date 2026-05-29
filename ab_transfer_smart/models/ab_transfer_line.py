# -*- coding: utf-8 -*-

from odoo import fields, models


class AbTransferLine(models.Model):
    _inherit = "ab_transfer_line"

    smart_source_stock_qty = fields.Float(
        string="Source Stock",
        digits=(16, 3),
        readonly=True,
        copy=False,
    )
    smart_destination_stock_qty = fields.Float(
        string="Destination Stock",
        digits=(16, 3),
        readonly=True,
        copy=False,
    )
    smart_total_3_months_sales = fields.Float(
        string="3 Months Sales",
        digits=(16, 3),
        readonly=True,
        copy=False,
    )
