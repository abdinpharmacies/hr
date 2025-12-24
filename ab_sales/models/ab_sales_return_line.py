# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import UserError
import decimal

PARAM_STR = '?'  # نفس المتغير الموجود عندك


def _to_native(v):
    """Normalize all values so Odoo never receives Decimal or strange types."""
    if isinstance(v, decimal.Decimal):
        # int لو مفيش كسور – غير كده float
        if v == v.to_integral():
            return int(v)
        return float(v)
    if v is None:
        return False
    return v


class AbdinSalesReturnLine(models.Model):
    _name = 'ab_sales_return_line'
    _description = 'E-Plus Sales Return Line'
    _inherit = ['ab_product_qty']
    _order = 'id'

    header_id = fields.Many2one(
        'ab_sales_return_header',
        string="Return Header",
        required=True,
        ondelete='cascade',
    )

    sale_line_id = fields.Integer(
        string="Original Line (optional)",
    )

    qty_str = fields.Char(
        string='Qty',
        required=True,
        default='0',
        help='Enter arithmetic expression, e.g. 1/3, 2.5*4, 10-3, 2*1.25',
    )

    product_id = fields.Many2one(
        'ab_product',
        string="Product",
        required=False,
        readonly=True,
    )

    qty_sold = fields.Float(string="Sold Qty", readonly=True)
    max_returnable_qty = fields.Float(
        digits=(10,4),
        string="Max Returnable",
        help="Maximum quantity allowed to be returned for this line.",
        readonly=True,
    )
    qty_to_return = fields.Float(string="Qty to return")

    sell_price = fields.Float(string="Sell Price", readonly=True, )
    cost = fields.Float(string="Cost", readonly=True, )

    line_value = fields.Float(
        string="Line Value",
        compute='_compute_line_value',
        store=True,
    )

    # مفاتيح الربط مع E-Plus
    itm_eplus_id = fields.Integer(
        string="E-Plus Item ID (itm_id)",
        help="Item ID in E-Plus (item_catalog.itm_id).", readonly=True,
    )
    sth_id = fields.Integer(
        string="sth_id",
        help="Original sales_trans_h.sth_id (E-Plus header ID).",
        readonly=True,
    )
    sto_id = fields.Integer(
        string="sto_id",
        help="Store ID in Item_Class_Store / sales_trans_d.",
        readonly=True,
    )
    c_id = fields.Integer(
        string="c_id",
        help="Class/source ID used in sales_trans_d and Item_Class_Store (batch).",
        readonly=True,
    )
    std_id = fields.Integer(
        string="std_id",
        help="Row ID inside sales_trans_d. نحتاجه في WHERE بتحديث سطر الفاتورة.",
        readonly=True,
    )

    itm_nexist = fields.Boolean(default=False, readonly=True, )

    @api.depends('qty', 'sell_price')
    def _compute_line_value(self):
        for rec in self:
            rec.line_value = (rec.qty or 0.0) * (rec.sell_price or 0.0)

    @api.constrains('qty', 'max_returnable_qty')
    def _check_qty_limits(self):
        for rec in self:
            if rec.qty < 0:
                raise UserError(_("Return quantity cannot be negative."))
