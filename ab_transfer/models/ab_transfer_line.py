# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AbTransferLine(models.Model):
    _name = "ab_transfer_line"
    _description = "Transfer Line"
    _order = "id desc"

    header_id = fields.Many2one(
        "ab_transfer_header",
        string="Transfer Header",
        required=True,
        ondelete="cascade",
    )

    from_store_id = fields.Many2one(
        "ab_store",
        string="From Store",
        required=True,
    )

    to_store_id = fields.Many2one(
        "ab_store",
        string="To Store",
        required=True,
    )

    product_id = fields.Many2one(
        "ab_product",
        string="Product",
        required=True,
    )

    class_id = fields.Integer(
        string="Class ID",
        required=True,
    )

    qty = fields.Float(
        string="Quantity",
        required=True,
        digits=(16, 3),
        default=1.0,
    )

    expiry_date = fields.Date(
        string="Expiry Date",
        required=True,
    )

    user_id = fields.Many2one(
        "ab_costcenter",
        string="User",
        required=True,
    )

    uom_id = fields.Many2one(
        "ab_product_uom",
        string="UOM",
        required=True,
    )

    sell_price = fields.Float(
        string="Sell Price",
        digits=(16, 3),
        compute="_compute_prices",
        store=True,
    )

    cost = fields.Float(
        string="Cost",
        digits=(16, 3),
        compute="_compute_prices",
        store=True,
    )

    purchase_price = fields.Float(
        string="Purchase Price",
        digits=(16, 3),
        compute="_compute_prices",
        store=True,
    )

    tax_value = fields.Float(
        string="Tax Value",
        digits=(16, 3),
        compute="_compute_prices",
        store=True,
    )

    state = fields.Selection(
        related="header_id.selection",
        store=True,
        string="Status",
    )

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )

    @api.depends("product_id", "from_store_id", "class_id")
    def _compute_prices(self):
        """
        مبدئيًا نسيب الأسعار صفر داخل أودو،
        لأن التسعير النهائي بيتسحب من SQL Server وقت الإرسال.
        لو عندك جدول محلي داخل Odoo للأسعار تقدر تبدل المنطق هنا.
        """
        for rec in self:
            rec.sell_price = 0.0
            rec.cost = 0.0
            rec.purchase_price = 0.0
            rec.tax_value = 0.0

    @api.constrains("qty")
    def _check_qty(self):
        for rec in self:
            if rec.qty <= 0:
                raise ValidationError(_("الكمية يجب أن تكون أكبر من صفر."))

    @api.constrains("from_store_id", "to_store_id")
    def _check_store_difference(self):
        for rec in self:
            if rec.from_store_id and rec.to_store_id and rec.from_store_id == rec.to_store_id:
                raise ValidationError(_("لا يمكن أن يكون المخزن المصدر هو نفس المخزن الهدف."))

    @api.constrains("expiry_date")
    def _check_expiry_date(self):
        for rec in self:
            if not rec.expiry_date:
                raise ValidationError(_("تاريخ الصلاحية مطلوب."))

    @api.onchange("header_id")
    def _onchange_header_id(self):
        for rec in self:
            if rec.header_id:
                rec.from_store_id = rec.header_id.from_store_id.id if rec.header_id.from_store_id else False
                rec.to_store_id = rec.header_id.to_store_id.id if rec.header_id.to_store_id else False
                rec.user_id = rec.header_id.user_id.id if rec.header_id.user_id else False

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """
        لو حابب بعدين تجيب default class_id أو uom_id من المنتج،
        تقدر تضيف المنطق هنا.
        """
        return

    def name_get(self):
        result = []
        for rec in self:
            name = "%s - %s" % (
                rec.product_id.display_name if rec.product_id else _("Product"),
                rec.qty or 0,
            )
            result.append((rec.id, name))
        return result