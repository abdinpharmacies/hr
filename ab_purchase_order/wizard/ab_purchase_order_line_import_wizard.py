import base64
import csv
import io

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AbPurchaseOrderLineImportWizard(models.TransientModel):
    _name = "ab_purchase_order_line_import_wizard"
    _description = "Ab Purchase Order Line CSV Import Wizard"

    order_id = fields.Many2one("ab_purchase_order", required=True)
    file_data = fields.Binary(required=True)
    file_name = fields.Char()
    has_header = fields.Boolean(default=True)

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        if "order_id" in fields_list and not vals.get("order_id"):
            active_id = self.env.context.get("active_id")
            if active_id:
                vals["order_id"] = active_id
        return vals

    @api.model
    def _to_float_or_none(self, value):
        text = (str(value or "")).strip()
        if not text:
            return None
        try:
            return float(text)
        except Exception:
            raise UserError(_("Invalid number value: %s") % text)

    def action_import(self):
        self.ensure_one()
        order = self.order_id.exists()
        if not order:
            raise UserError(_("Purchase order not found."))
        if order.state != "draft":
            raise UserError(_("Only draft purchase orders can import lines."))
        if not self.file_data:
            raise UserError(_("Please upload a CSV file first."))

        try:
            content = base64.b64decode(self.file_data).decode("utf-8-sig")
        except Exception:
            raise UserError(_("Invalid CSV file encoding. Use UTF-8."))

        stream = io.StringIO(content)
        if self.has_header:
            reader = csv.DictReader(stream, skipinitialspace=True)
            headers = [str(name or "").strip() for name in (reader.fieldnames or [])]
            if "product_id" not in headers:
                raise UserError(_("CSV must include a 'product_id' column."))
            if "base_code" not in headers:
                raise UserError(_("CSV must include a 'base_code' column."))
        else:
            reader = csv.DictReader(
                stream,
                skipinitialspace=True,
                fieldnames=[
                    "product_id",
                    "selected_qty",
                    "sales_qty",
                    "balance",
                    "need_qty",
                    "suggested_qty",
                    "base_code",
                ],
            )

        aggregated = {}
        row_index = 1 if self.has_header else 0
        for row in reader:
            row_index += 1
            try:
                product_code = str(row.get("product_id") or "").strip()
                product_id = self.env['ab_product'].with_context(active_test=False).search(
                    [('code', '=ilike', product_code)], limit=1).id

            except Exception:
                raise UserError(_("Row %s: invalid product_id.") % row_index)
            if product_id <= 0:
                print(product_id, product_code)
                raise UserError(_("Row %s: product_id must be greater than zero.") % row_index)

            selected_qty = self._to_float_or_none(row.get("selected_qty"))
            sales_qty = self._to_float_or_none(row.get("sales_qty"))
            balance = self._to_float_or_none(row.get("balance"))
            need_qty = self._to_float_or_none(row.get("need_qty"))
            suggested_qty = self._to_float_or_none(row.get("suggested_qty"))
            base_code = self.order_id._normalize_base_code(
                row.get("base_code"), product_id=product_id
            )

            sales_qty = float(sales_qty or 0.0)
            balance = float(balance or 0.0)
            if need_qty is None:
                need_qty = max(sales_qty - balance, 0.0)
            if suggested_qty is None:
                suggested_qty = need_qty
            if selected_qty is None:
                selected_qty = suggested_qty
            sales_qty = max(sales_qty, 0.0)
            balance = max(balance, 0.0)
            need_qty = max(need_qty, 0.0)
            suggested_qty = max(suggested_qty, 0.0)
            selected_qty = max(selected_qty, 0.0)

            bucket = aggregated.setdefault(
                product_id,
                {
                    "base_code": base_code,
                    "sales_qty": 0.0,
                    "balance": 0.0,
                    "need_qty": 0.0,
                    "suggested_qty": 0.0,
                    "selected_qty": 0.0,
                },
            )
            bucket["base_code"] = base_code or bucket["base_code"]
            bucket["sales_qty"] += sales_qty
            bucket["balance"] += balance
            bucket["need_qty"] += need_qty
            bucket["suggested_qty"] += suggested_qty
            bucket["selected_qty"] += selected_qty

        if not aggregated:
            raise UserError(_("CSV file has no data rows."))

        product_ids = list(aggregated.keys())
        products = self.env["ab_product"].browse(product_ids).exists()
        product_by_id = {product.id: product for product in products}
        missing_ids = sorted(set(product_ids) - set(product_by_id.keys()))
        if missing_ids:
            raise UserError(_("Unknown product_id values: %s") % ", ".join(map(str, missing_ids)))

        order.line_ids.with_context(skip_summary_sync=True).unlink()
        for product_id in sorted(product_by_id, key=lambda pid: product_by_id[pid].name or ""):
            product = product_by_id[product_id]
            row = aggregated[product_id]
            self.env["ab_purchase_order_line"].with_context(skip_summary_sync=True).create(
                {
                    "order_id": order.id,
                    "product_id": product.id,
                    "base_code": row["base_code"],
                    "sales_qty": order._round_qty(row["sales_qty"]),
                    "balance": order._round_qty(row["balance"]),
                    "need_qty": order._round_qty(row["need_qty"]),
                    "suggested_qty": order._round_qty(row["suggested_qty"]),
                    "selected_qty": order._round_qty(row["selected_qty"]),
                }
            )

        order._rebuild_summaries_from_lines()
        self.env["ab_purchase_order_api"]._sync_profiles(order)

        return {
            "type": "ir.actions.act_window",
            "name": _("Purchase Order"),
            "res_model": "ab_purchase_order",
            "res_id": order.id,
            "view_mode": "form",
            "target": "current",
        }
