# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AbSalesUiApi(models.TransientModel):
    _name = "ab_sales_ui_api"
    _description = "Sales UI API"

    create_date = fields.Datetime(readonly=True)

    @api.model
    def _require_models(self, *model_names):
        missing = [m for m in model_names if m not in self.env.registry]
        if missing:
            raise UserError(_("Missing required models: %s") % ", ".join(missing))

    @api.model
    def _safe_fields(self, model_name, desired_fields):
        self._require_models(model_name)
        model_fields = self.env[model_name]._fields
        result = [field for field in (desired_fields or []) if field in model_fields]
        if "id" not in result:
            result.insert(0, "id")
        return result

    @api.model
    def _safe_domain(self, model_name, domain):
        self._require_models(model_name)
        model_fields = self.env[model_name]._fields
        safe_domain = []
        for token in domain or []:
            if token in ("|", "&", "!"):
                safe_domain.append(token)
                continue
            if not isinstance(token, (list, tuple)) or len(token) < 3:
                continue
            field_name = token[0]
            if field_name in model_fields:
                safe_domain.append(tuple(token))
        return safe_domain

    @api.model
    def _filter_vals(self, model_name, vals):
        self._require_models(model_name)
        model_fields = self.env[model_name]._fields
        return {key: value for key, value in (vals or {}).items() if key in model_fields}

    @api.model
    def search_products(self, query="", limit=60):
        self._require_models("ab_product")
        Product = self.env["ab_product"]
        domain = [("active", "=", True), ("allow_sale", "=", True)]
        query = (query or "")
        query = query.replace("*", "%").replace(" ", "%") + "%"
        if query:
            domain = ["|", ("name", "=ilike", query), ("code", "ilike", query)] + domain
        domain = self._safe_domain("ab_product", domain)
        fields_list = self._safe_fields(
            "ab_product",
            ["name", "product_card_name", "code", "default_price", "allow_sell_fraction"],
        )
        return Product.search_read(domain, fields_list, limit=limit, order="name")

    @api.model
    def apply_products(self, header_id, items):
        self._require_models("ab_sales_header", "ab_sales_line", "ab_product")
        if not header_id:
            raise UserError(_("Missing header_id."))

        header = self.env["ab_sales_header"].browse(int(header_id)).exists()
        if not header:
            raise UserError(_("Sales header not found."))

        items = items or []
        if not isinstance(items, list):
            raise UserError(_("Invalid items payload."))

        SalesLine = self.env["ab_sales_line"]
        lines_to_recompute = SalesLine.browse()
        created = 0
        updated = 0

        existing_lines_by_product = {l.product_id.id: l for l in header.line_ids}
        product_ids = []
        for item in items:
            try:
                pid = int((item or {}).get("product_id") or 0)
            except Exception:
                pid = 0
            if pid:
                product_ids.append(pid)
        products = self.env["ab_product"].browse(list(set(product_ids))).exists()
        default_price_by_product = {p.id: (p.default_price or 0.0) for p in products}

        for item in items:
            item = item or {}
            product_id = item.get("product_id")
            qty = item.get("qty")
            try:
                product_id = int(product_id)
                qty = float(qty)
            except Exception:
                continue
            if not product_id or qty <= 0:
                continue

            if product_id in existing_lines_by_product:
                line = existing_lines_by_product[product_id]
                current_qty = float(getattr(line, "qty", 0.0) or 0.0)
                new_qty = current_qty + qty
                write_vals = {"qty_str": str(new_qty)}
                if header.status != "saved":
                    write_vals["sell_price"] = default_price_by_product.get(product_id, 0.0)
                write_vals = self._filter_vals("ab_sales_line", write_vals)
                if write_vals:
                    line.write(write_vals)
                    updated += 1
                    lines_to_recompute |= line
                continue

            create_vals = {
                "header_id": header.id,
                "product_id": product_id,
                "qty_str": str(qty),
            }
            if header.status != "saved":
                create_vals["sell_price"] = default_price_by_product.get(product_id, 0.0)
            create_vals = self._filter_vals("ab_sales_line", create_vals)
            new_line = SalesLine.create(create_vals)
            created += 1
            lines_to_recompute |= new_line

        # Recompute inventory JSON after applying products (if supported by the model).
        if lines_to_recompute and hasattr(lines_to_recompute, "_recompute_inventory_json"):
            lines_to_recompute._recompute_inventory_json()

        return {"created": created, "updated": updated}
