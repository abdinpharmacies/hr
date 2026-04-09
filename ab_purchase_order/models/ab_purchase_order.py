from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_round


QTY_PRECISION = 3


class AbPurchaseOrder(models.Model):
    _name = "ab_purchase_order"
    _description = "Ab Purchase Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="New", required=True, copy=False, tracking=True)
    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        index=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    analysis_days = fields.Integer(default=30, required=True, tracking=True)
    analysis_date = fields.Date(
        default=lambda self: fields.Date.context_today(self),
        required=True,
        tracking=True,
    )
    store_ids = fields.Many2many(
        "ab_store",
        "ab_purchase_order_store_rel",
        "order_id",
        "store_id",
        string="Stores",
    )
    summary_ids = fields.One2many(
        "ab_purchase_order_summary",
        "order_id",
        string="Base Summaries",
        copy=False,
    )
    line_ids = fields.One2many(
        "ab_purchase_order_line",
        "order_id",
        string="Product Lines",
        copy=False,
    )
    change_ids = fields.One2many(
        "ab_purchase_order_change",
        "order_id",
        string="Changes",
        copy=False,
    )
    note = fields.Text()
    store_count = fields.Integer(compute="_compute_totals", store=True)
    summary_count = fields.Integer(compute="_compute_totals", store=True)
    line_count = fields.Integer(compute="_compute_totals", store=True)
    total_sales_qty = fields.Float(compute="_compute_totals", store=True)
    total_balance = fields.Float(compute="_compute_totals", store=True)
    total_need_qty = fields.Float(compute="_compute_totals", store=True)
    total_suggested_qty = fields.Float(compute="_compute_totals", store=True)
    total_selected_qty = fields.Float(compute="_compute_totals", store=True)

    @api.depends(
        "store_ids",
        "summary_ids.sales_qty",
        "summary_ids.balance",
        "summary_ids.need_qty",
        "summary_ids.suggested_qty",
        "summary_ids.selected_qty",
        "line_ids",
    )
    def _compute_totals(self):
        for rec in self:
            rec.store_count = len(rec.store_ids)
            rec.summary_count = len(rec.summary_ids)
            rec.line_count = len(rec.line_ids)
            rec.total_sales_qty = sum(rec.summary_ids.mapped("sales_qty"))
            rec.total_balance = sum(rec.summary_ids.mapped("balance"))
            rec.total_need_qty = sum(rec.summary_ids.mapped("need_qty"))
            rec.total_suggested_qty = sum(rec.summary_ids.mapped("suggested_qty"))
            rec.total_selected_qty = sum(rec.summary_ids.mapped("selected_qty"))

    @api.constrains("analysis_days")
    def _check_analysis_days(self):
        for rec in self:
            if rec.analysis_days <= 0:
                raise UserError(_("Analysis days must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == "New":
                vals["name"] = seq.next_by_code("ab_purchase_order") or "New"
        return super().create(vals_list)

    @api.model
    def _round_qty(self, value):
        return float_round(float(value or 0.0), precision_digits=QTY_PRECISION)

    @api.model
    def _qty_changed(self, first, second):
        return float_compare(
            float(first or 0.0),
            float(second or 0.0),
            precision_digits=QTY_PRECISION,
        )

    @api.model
    def _purchase_store_domain(self):
        return [("active", "=", True), ("allow_purchase", "=", True)]

    @api.model
    def _normalize_base_code(self, value, product_id=None):
        code = (value or "").strip().upper()
        if code:
            return code
        if product_id:
            return f"BP_{int(product_id):05d}"
        return False

    def action_open_planner(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "name": _("Purchase Planner"),
            "tag": "ab_purchase_order.planner",
            "params": {"order_id": self.id},
        }

    def action_open_line_csv_import_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Lines CSV"),
            "res_model": "ab_purchase_order_line_import_wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_order_id": self.id,
            },
        }

    def action_confirm(self):
        for rec in self:
            rec.state = "confirmed"
        return True

    def action_set_draft(self):
        for rec in self:
            rec.state = "draft"
        return True

    def action_cancel(self):
        for rec in self:
            rec.state = "cancelled"
        return True

    def _rebuild_summaries_from_lines(self):
        Summary = self.env["ab_purchase_order_summary"]
        for order in self:
            lines = order.line_ids
            aggregates = defaultdict(
                lambda: {
                    "product_id": 0,
                    "sales_qty": 0.0,
                    "balance": 0.0,
                    "need_qty": 0.0,
                    "suggested_qty": 0.0,
                    "selected_qty": 0.0,
                }
            )
            for line in lines:
                code = self._normalize_base_code(line.base_code, product_id=line.product_id.id)
                if line.base_code != code:
                    line.with_context(skip_summary_sync=True).write({"base_code": code})
                bucket = aggregates[code]
                if not bucket["product_id"] and line.product_id:
                    bucket["product_id"] = line.product_id.id
                bucket["sales_qty"] += float(line.sales_qty or 0.0)
                bucket["balance"] += float(line.balance or 0.0)
                bucket["need_qty"] += float(line.need_qty or 0.0)
                bucket["suggested_qty"] += float(line.suggested_qty or 0.0)
                bucket["selected_qty"] += float(line.selected_qty or 0.0)

            existing_by_code = {summary.base_code: summary for summary in order.summary_ids}
            summary_by_code = {}
            for code, values in aggregates.items():
                summary = existing_by_code.get(code)
                vals = {
                    "product_id": values["product_id"] or False,
                    "sales_qty": order._round_qty(values["sales_qty"]),
                    "balance": order._round_qty(values["balance"]),
                    "need_qty": order._round_qty(values["need_qty"]),
                    "suggested_qty": order._round_qty(values["suggested_qty"]),
                    "selected_qty": order._round_qty(values["selected_qty"]),
                }
                if summary:
                    summary.write(vals)
                else:
                    summary = Summary.create(
                        {
                            "order_id": order.id,
                            "base_code": code,
                            **vals,
                        }
                    )
                summary_by_code[code] = summary

            for line in lines:
                target = summary_by_code.get(line.base_code)
                if target and line.summary_id != target:
                    line.with_context(skip_summary_sync=True).write({"summary_id": target.id})

            obsolete = order.summary_ids.filtered(lambda rec: rec.base_code not in aggregates)
            if obsolete:
                obsolete.unlink()

    def _serialize_for_ui(self):
        self.ensure_one()
        changes = self.change_ids.sorted(
            lambda change: (change.change_date or fields.Datetime.now(), change.id),
            reverse=True,
        )
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "analysis_days": self.analysis_days,
            "analysis_date": fields.Date.to_string(self.analysis_date)
            if self.analysis_date
            else False,
            "store_ids": self.store_ids.ids,
            "store_names": self.store_ids.mapped("name"),
            "summary_count": self.summary_count,
            "line_count": self.line_count,
            "total_sales_qty": self._round_qty(self.total_sales_qty),
            "total_balance": self._round_qty(self.total_balance),
            "total_need_qty": self._round_qty(self.total_need_qty),
            "total_suggested_qty": self._round_qty(self.total_suggested_qty),
            "total_selected_qty": self._round_qty(self.total_selected_qty),
            "summaries": [
                summary._serialize_for_ui()
                for summary in self.summary_ids.sorted(lambda rec: (rec.base_code or "", rec.id))
            ],
            "lines": [
                line._serialize_for_ui()
                for line in self.line_ids.sorted(
                    lambda rec: (rec.base_code or "", rec.name or "", rec.id)
                )
            ],
            "changes": [change._serialize_for_ui() for change in changes[:100]],
        }


class AbPurchaseOrderSummary(models.Model):
    _name = "ab_purchase_order_summary"
    _description = "Ab Purchase Order Summary"
    _order = "base_code, id"

    order_id = fields.Many2one(
        "ab_purchase_order", required=True, ondelete="cascade", index=True
    )
    user_id = fields.Many2one(related="order_id.user_id", store=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    product_id = fields.Many2one("ab_product", required=True, index=True)
    product_code = fields.Char(related="product_id.code", store=True, index=True)
    name = fields.Char(related="product_id.name", store=True)
    base_code = fields.Char(required=True, index=True)
    sales_qty = fields.Float(digits=(18, 3))
    balance = fields.Float(digits=(18, 3))
    need_qty = fields.Float(digits=(18, 3))
    suggested_qty = fields.Float(digits=(18, 3))
    selected_qty = fields.Float(digits=(18, 3))
    line_ids = fields.One2many(
        "ab_purchase_order_line",
        "summary_id",
        string="Lines",
        copy=False,
    )
    is_user_changed = fields.Boolean(compute="_compute_is_user_changed", store=True)

    _uniq_order_base_code = models.Constraint(
        "UNIQUE(order_id, base_code)",
        _("Each base code can only appear once per purchase order."),
    )

    @api.depends("suggested_qty", "selected_qty")
    def _compute_is_user_changed(self):
        for rec in self:
            rec.is_user_changed = bool(
                rec.order_id._qty_changed(rec.suggested_qty, rec.selected_qty)
            )

    def _serialize_for_ui(self):
        self.ensure_one()
        return {
            "id": self.id,
            "base_code": self.base_code,
            "sales_qty": self.order_id._round_qty(self.sales_qty),
            "balance": self.order_id._round_qty(self.balance),
            "need_qty": self.order_id._round_qty(self.need_qty),
            "suggested_qty": self.order_id._round_qty(self.suggested_qty),
            "selected_qty": self.order_id._round_qty(self.selected_qty),
            "is_user_changed": bool(self.is_user_changed),
        }


class AbPurchaseOrderLine(models.Model):
    _name = "ab_purchase_order_line"
    _description = "Ab Purchase Order Line"
    _order = "base_code, name, id"

    order_id = fields.Many2one(
        "ab_purchase_order", required=True, ondelete="cascade", index=True
    )
    summary_id = fields.Many2one(
        "ab_purchase_order_summary", ondelete="set null", index=True
    )
    user_id = fields.Many2one(related="order_id.user_id", store=True, index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    product_id = fields.Many2one("ab_product", required=True, index=True)
    product_code = fields.Char(related="product_id.code", store=True, index=True)
    name = fields.Char(related="product_id.name", store=True)
    base_code = fields.Char(required=True, index=True)
    sales_qty = fields.Float(digits=(18, 3))
    balance = fields.Float(digits=(18, 3))
    need_qty = fields.Float(digits=(18, 3))
    suggested_qty = fields.Float(digits=(18, 3))
    selected_qty = fields.Float(digits=(18, 3))
    is_user_changed = fields.Boolean(compute="_compute_is_user_changed", store=True)

    _uniq_order_product = models.Constraint(
        "UNIQUE(order_id, product_id)",
        _("Each product can only appear once per purchase order."),
    )

    @api.depends("suggested_qty", "selected_qty")
    def _compute_is_user_changed(self):
        for rec in self:
            rec.is_user_changed = bool(
                rec.order_id._qty_changed(rec.suggested_qty, rec.selected_qty)
            )

    @api.model_create_multi
    def create(self, vals_list):
        normalized_vals = []
        for vals in vals_list:
            vals = dict(vals)
            order = False
            if vals.get("order_id"):
                order = self.env["ab_purchase_order"].browse(int(vals["order_id"])).exists()
            product_id = int(vals.get("product_id") or 0)
            if order and product_id:
                vals["base_code"] = order._normalize_base_code(
                    vals.get("base_code"), product_id=product_id
                )
            normalized_vals.append(vals)
        vals_list = normalized_vals
        records = super().create(vals_list)
        if not self.env.context.get("skip_summary_sync"):
            records.mapped("order_id")._rebuild_summaries_from_lines()
        return records

    def write(self, vals):
        trigger_fields = {
            "base_code",
            "sales_qty",
            "balance",
            "need_qty",
            "suggested_qty",
            "selected_qty",
            "product_id",
        }
        if ("base_code" in vals or "product_id" in vals) and len(self) > 1:
            for rec in self:
                rec_vals = dict(vals)
                next_product_id = int(rec_vals.get("product_id") or rec.product_id.id or 0)
                rec_vals["base_code"] = rec.order_id._normalize_base_code(
                    rec_vals.get("base_code"), product_id=next_product_id
                )
                super(AbPurchaseOrderLine, rec.with_context(skip_summary_sync=True)).write(rec_vals)
            if not self.env.context.get("skip_summary_sync") and trigger_fields.intersection(
                vals.keys()
            ):
                self.mapped("order_id")._rebuild_summaries_from_lines()
            return True
        if "base_code" in vals or "product_id" in vals:
            next_product_id = int(vals.get("product_id") or self[:1].product_id.id or 0)
            vals = dict(vals)
            vals["base_code"] = self[:1].order_id._normalize_base_code(
                vals.get("base_code"), product_id=next_product_id
            )
        res = super().write(vals)
        if not self.env.context.get("skip_summary_sync") and trigger_fields.intersection(
            vals.keys()
        ):
            self.mapped("order_id")._rebuild_summaries_from_lines()
        return res

    def unlink(self):
        orders = self.mapped("order_id")
        res = super().unlink()
        if not self.env.context.get("skip_summary_sync"):
            orders._rebuild_summaries_from_lines()
        return res

    def _serialize_for_ui(self):
        self.ensure_one()
        return {
            "id": self.id,
            "summary_id": self.summary_id.id if self.summary_id else False,
            "product_id": self.product_id.id,
            "product_code": self.product_code,
            "name": self.name,
            "base_code": self.base_code,
            "sales_qty": self.order_id._round_qty(self.sales_qty),
            "balance": self.order_id._round_qty(self.balance),
            "need_qty": self.order_id._round_qty(self.need_qty),
            "suggested_qty": self.order_id._round_qty(self.suggested_qty),
            "selected_qty": self.order_id._round_qty(self.selected_qty),
            "is_user_changed": bool(self.is_user_changed),
        }


class AbPurchaseOrderUserProfile(models.Model):
    _name = "ab_purchase_order_user_profile"
    _description = "Ab Purchase Order User Profile"
    _order = "write_date desc, id desc"

    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        index=True,
    )
    product_id = fields.Many2one("ab_product", required=True, index=True)
    product_code = fields.Char(related="product_id.code", store=True, index=True)
    product_name = fields.Char(related="product_id.name", store=True)
    last_total_qty = fields.Float(
        compute="_compute_last_total_qty", store=True, digits=(18, 3)
    )
    line_ids = fields.One2many(
        "ab_purchase_order_user_profile_line",
        "profile_id",
        string="Suggestion Lines",
        copy=False,
    )
    active = fields.Boolean(default=True)

    _uniq_user_product = models.Constraint(
        "UNIQUE(user_id, product_id)",
        _("Each user can only have one suggestion profile per product."),
    )

    @api.depends("line_ids.qty")
    def _compute_last_total_qty(self):
        for rec in self:
            rec.last_total_qty = sum(rec.line_ids.mapped("qty"))


class AbPurchaseOrderUserProfileLine(models.Model):
    _name = "ab_purchase_order_user_profile_line"
    _description = "Ab Purchase Order User Profile Line"
    _order = "qty desc, id"

    profile_id = fields.Many2one(
        "ab_purchase_order_user_profile",
        required=True,
        ondelete="cascade",
        index=True,
    )
    product_id = fields.Many2one("ab_product", required=True, index=True)
    product_code = fields.Char(related="product_id.code", store=True)
    product_name = fields.Char(related="product_id.name", store=True)
    qty = fields.Float(required=True, digits=(18, 3))

    _uniq_profile_product = models.Constraint(
        "UNIQUE(profile_id, product_id)",
        _("Each product can only appear once per user suggestion profile."),
    )


class AbPurchaseOrderChange(models.Model):
    _name = "ab_purchase_order_change"
    _description = "Ab Purchase Order Change"
    _order = "change_date desc, id desc"

    order_id = fields.Many2one(
        "ab_purchase_order", required=True, ondelete="cascade", index=True
    )
    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        index=True,
    )
    change_date = fields.Datetime(
        default=lambda self: fields.Datetime.now(), required=True, index=True
    )
    change_level = fields.Selection(
        [
            ("summary", "Summary"),
            ("line", "Line"),
        ],
        required=True,
    )
    base_code = fields.Char(index=True)
    product_id = fields.Many2one("ab_product", required=True, index=True)
    product_code = fields.Char(required=True, index=True)
    product_name = fields.Char(required=True)
    old_qty = fields.Float(digits=(18, 3))
    new_qty = fields.Float(digits=(18, 3))

    def _serialize_for_ui(self):
        self.ensure_one()
        return {
            "id": self.id,
            "change_level": self.change_level,
            "base_code": self.base_code or "",
            "product_code": self.product_code or "",
            "product_name": self.product_name or "",
            "old_qty": self.order_id._round_qty(self.old_qty),
            "new_qty": self.order_id._round_qty(self.new_qty),
            "change_date": fields.Datetime.to_string(self.change_date)
            if self.change_date
            else False,
            "user_name": self.user_id.name,
        }
