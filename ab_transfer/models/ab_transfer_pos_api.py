# -*- coding: utf-8 -*-

from odoo import api, models, _
from odoo.exceptions import UserError, ValidationError


class AbTransferPosApi(models.TransientModel):
    _name = "ab_transfer_pos_api"
    _description = "Transfer POS API"

    @api.model
    def _require_models(self, *model_names):
        missing = [model_name for model_name in model_names if model_name not in self.env.registry]
        if missing:
            raise UserError(_("Missing required models: %s") % ", ".join(missing))

    @api.model
    def _filter_vals(self, model_name, vals):
        self._require_models(model_name)
        model_fields = self.env[model_name]._fields
        return {key: value for key, value in (vals or {}).items() if key in model_fields}

    @api.model
    def _default_from_store(self):
        Header = self.env["ab_transfer_header"]
        store = Header._get_default_source_store()
        return store if store and store.exists() else self.env["ab_store"].browse()

    @api.model
    def _default_user(self):
        Header = self.env["ab_transfer_header"]
        user_id = Header._default_user_id()
        return self.env["ab_costcenter"].browse(user_id).exists() if user_id else self.env["ab_costcenter"].browse()

    @api.model
    def pos_defaults(self):
        self._require_models("ab_transfer_header")
        store = self._default_from_store()
        user = self._default_user()
        return {
            "from_store": {
                "id": store.id if store else False,
                "name": store.display_name if store else "",
                "code": store.code if store else "",
            },
            "user": {
                "id": user.id if user else False,
                "name": user.display_name if user else "",
                "code": user.code if user and "code" in user._fields else "",
            },
        }

    @api.model
    def _inventory_balance_by_product(self, from_store, products):
        if not from_store or not products:
            return {}

        product_by_serial = {}
        for product in products:
            try:
                serial = int(product.eplus_serial or 0)
            except Exception:
                serial = 0
            if serial:
                product_by_serial[serial] = product.id
        if not product_by_serial:
            return {}

        header = self.env["ab_transfer_header"].new({"from_store_id": from_store.id})
        balances = {product.id: 0.0 for product in products}
        placeholders = ", ".join(["?"] * len(product_by_serial))
        params = (header._get_ref_id(from_store, "From Store"), *product_by_serial.keys())
        query = f"""
            SELECT
                ics.itm_id,
                SUM(
                    CASE
                        WHEN ISNULL(ic.itm_unit1_unit3, 0) = 0 THEN 0
                        ELSE ISNULL(ics.itm_qty, 0) / ic.itm_unit1_unit3
                    END
                ) AS qty
            FROM Item_Class_Store ics
            INNER JOIN item_catalog ic ON ic.itm_id = ics.itm_id
            WHERE ics.sto_id = ?
              AND ics.itm_id IN ({placeholders})
              AND ISNULL(ics.itm_qty, 0) > 0
            GROUP BY ics.itm_id
        """
        try:
            with header._get_sql_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(query, params)
                    for row in cursor.fetchall() or []:
                        product_id = product_by_serial.get(int(row[0] or 0))
                        if product_id:
                            balances[product_id] = float(row[1] or 0.0)
        except Exception:
            return balances
        return balances

    @api.model
    def pos_product_search(self, search=None, from_store_id=None, limit=24):
        self._require_models("ab_transfer_header", "ab_product")
        search_term = (search or "").strip()
        try:
            limit = int(limit or 24)
        except Exception:
            limit = 24
        limit = max(1, min(limit, 80))

        if from_store_id:
            from_store = self.env["ab_store"].browse(int(from_store_id)).exists()
        else:
            from_store = self._default_from_store()

        domain = [("active", "=", True)]
        if search_term:
            domain = [
                "&",
                ("active", "=", True),
                "|",
                ("name", "ilike", search_term),
                ("code", "ilike", search_term),
            ]

        products = self.env["ab_product"].search(domain, limit=limit * 2)
        balances = self._inventory_balance_by_product(from_store, products)
        result = []
        for product in products:
            balance = float(balances.get(product.id, 0.0) or 0.0)
            if balance <= 0 and from_store:
                continue
            result.append({
                "id": product.id,
                "name": product.display_name or product.name or "",
                "code": product.code or "",
                "balance": balance,
                "uom_id": product.uom_id.id if product.uom_id else False,
                "uom_name": product.uom_id.name if product.uom_id else "",
            })
            if len(result) >= limit:
                break
        return result

    @api.model
    def pos_product_details(self, from_store_id, product_id):
        self._require_models("ab_transfer_header", "ab_transfer_line", "ab_product")
        try:
            from_store_id = int(from_store_id or 0)
            product_id = int(product_id or 0)
        except Exception:
            raise UserError(_("Invalid store or product."))
        if not from_store_id or not product_id:
            raise UserError(_("Source store and product are required."))

        header = self.env["ab_transfer_header"].new({"from_store_id": from_store_id})
        line = self.env["ab_transfer_line"].new({
            "header_id": header,
            "product_id": product_id,
        })
        line._recompute_inventory_json()
        line._apply_inventory_defaults()
        line._compute_inventory_metrics()
        line._compute_inventory_table_html()

        payload = line.inventory_json or {}
        rows = payload.get("data") or []
        balance = sum(float(row.get("qty") or 0.0) for row in rows)
        selected = line._get_selected_inventory_row()

        return {
            "product_id": line.product_id.id,
            "product_name": line.product_id.display_name or line.product_id.name or "",
            "product_code": line.product_id.code or "",
            "inventory_json": payload,
            "inventory_rows": rows,
            "inventory_table_html": line.inventory_table_html or "",
            "balance": balance,
            "class_id": int(selected.get("source_id") or 0),
            "expiry_date": str(selected.get("exp_date") or "").split(" ")[0],
            "sell_price": line.sell_price or 0.0,
            "cost": line.cost or 0.0,
            "purchase_price": line.purchase_price or 0.0,
            "tax_value": line.tax_value or 0.0,
            "uom_id": line.product_id.uom_id.id if line.product_id.uom_id else False,
            "uom_name": line.product_id.uom_id.name if line.product_id.uom_id else "",
        }

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        self._require_models("ab_transfer_header", "ab_transfer_line")
        if payload is None and kwargs:
            payload = kwargs
        if not payload or not isinstance(payload, dict):
            raise UserError(_("Invalid payload."))

        header_vals = self._filter_vals("ab_transfer_header", payload.get("header") or {})
        line_vals = payload.get("lines") or []

        if not header_vals.get("from_store_id"):
            default_store = self._default_from_store()
            header_vals["from_store_id"] = default_store.id if default_store else False
        if not header_vals.get("user_id"):
            default_user = self._default_user()
            header_vals["user_id"] = default_user.id if default_user else False

        if not header_vals.get("from_store_id"):
            raise UserError(_("Source store is required."))
        if not header_vals.get("to_store_id"):
            raise UserError(_("Destination store is required."))
        if not header_vals.get("user_id"):
            raise UserError(_("User is required."))
        if not line_vals:
            raise UserError(_("At least one line is required."))

        lines_to_create = []
        for line in line_vals:
            vals = self._filter_vals("ab_transfer_line", line or {})
            if not vals.get("product_id"):
                continue
            lines_to_create.append(vals)

        if not lines_to_create:
            raise UserError(_("At least one valid line is required."))

        header = self.env["ab_transfer_header"].create(header_vals)
        for vals in lines_to_create:
            vals["header_id"] = header.id
        self.env["ab_transfer_line"].create(lines_to_create)

        try:
            header.action_send_to_eplus()
        except (UserError, ValidationError):
            raise

        return {
            "type": "ir.actions.act_window",
            "name": _("Transfer"),
            "res_model": "ab_transfer_header",
            "view_mode": "form",
            "res_id": header.id,
        }
