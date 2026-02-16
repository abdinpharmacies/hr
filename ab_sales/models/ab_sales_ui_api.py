# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AbSalesUiApi(models.TransientModel):
    _name = "ab_sales_ui_api"
    _description = "Sales UI API"

    create_date = fields.Datetime(readonly=True)
    _POS_PRINTER_PARAM = "ab_sales.pos_printer_name"
    _POS_RECEIPT_HEADER_PARAM = "ab_sales.pos_receipt_header"
    _POS_RECEIPT_FOOTER_PARAM = "ab_sales.pos_receipt_footer"
    @api.model
    def get_printer_settings(self):
        config = self.env["ir.config_parameter"].sudo()
        header = config.get_param(self._POS_RECEIPT_HEADER_PARAM)
        footer = config.get_param(self._POS_RECEIPT_FOOTER_PARAM)
        if header is None:
            header = "Sales Receipt"
        if footer is None:
            footer = "Thank you."
        return {
            "printer_name": config.get_param(self._POS_PRINTER_PARAM, "") or "",
            "receipt_header": header,
            "receipt_footer": footer,
        }

    @api.model
    def set_printer_settings(self, printer_name=None, receipt_header=None, receipt_footer=None):
        name = (printer_name or "").strip()
        config = self.env["ir.config_parameter"].sudo()
        config.set_param(self._POS_PRINTER_PARAM, name)
        if receipt_header is not None:
            config.set_param(self._POS_RECEIPT_HEADER_PARAM, (receipt_header or "").strip())
        if receipt_footer is not None:
            config.set_param(self._POS_RECEIPT_FOOTER_PARAM, (receipt_footer or "").strip())
        return self.get_printer_settings()

    @api.model
    def get_sales_store_settings(self):
        header_model = self.env["ab_sales_header"]
        allowed_store_ids = header_model._get_allowed_store_ids()
        default_store_id = header_model._get_default_store_id()
        stores = self.env["ab_store"].browse(allowed_store_ids).exists()
        allowed_codes = [code for code in stores.mapped("code") if code]
        default_code = ""
        if default_store_id:
            default_store = self.env["ab_store"].browse(int(default_store_id)).exists()
            default_code = (default_store.code or "").strip() if default_store else ""
        return {
            "allowed_store_codes": allowed_codes,
            "default_store_code": default_code,
        }

    @api.model
    def _inventory_balance_by_serial(self, product_serials, store_id=None):
        """
        Return dict: {product_eplus_serial: balance}

        Prefers store-specific balances when present, otherwise falls back to
        store_id IS NULL (global) balances.
        """
        if not product_serials:
            return {}

        if "ab_sales_inventory" not in self.env.registry:
            return {}

        product_serials = [int(s) for s in product_serials if s]
        if not product_serials:
            return {}

        store_id = int(store_id) if store_id else None

        if store_id:
            self.env.cr.execute(
                """
                SELECT product_eplus_serial, balance, store_id
                FROM ab_sales_inventory
                WHERE product_eplus_serial = ANY (%s)
                  AND (store_id = %s OR store_id IS NULL)
                """,
                (product_serials, store_id),
            )
        else:
            self.env.cr.execute(
                """
                SELECT product_eplus_serial, balance, store_id
                FROM ab_sales_inventory
                WHERE product_eplus_serial = ANY (%s)
                  AND store_id IS NULL
                """,
                (product_serials,),
            )

        by_serial_global = {}
        by_serial_store = {}
        for serial, balance, inv_store_id in self.env.cr.fetchall():
            serial = int(serial or 0)
            if not serial:
                continue
            bal = float(balance or 0.0)
            if inv_store_id:
                by_serial_store[serial] = max(by_serial_store.get(serial, 0.0), bal)
            else:
                by_serial_global[serial] = max(by_serial_global.get(serial, 0.0), bal)

        out = dict(by_serial_global)
        out.update(by_serial_store)
        return out

    @api.model
    def _inventory_total_and_pos_balances_by_serial(self, product_serials, store_id=None):
        """
        Return tuple:
          - total_balance_by_serial: global balance (store_id IS NULL) only
          - pos_balance_by_serial: store-specific balance only (no fallback)
        """
        if not product_serials:
            return {}, {}

        if "ab_sales_inventory" not in self.env.registry:
            return {}, {}

        product_serials = [int(s) for s in product_serials if s]
        if not product_serials:
            return {}, {}

        store_id = int(store_id) if store_id else None

        if store_id:
            self.env.cr.execute(
                """
                SELECT product_eplus_serial,
                       MAX(CASE WHEN store_id = %s THEN balance END)    AS pos_balance,
                       MAX(CASE WHEN store_id IS NULL THEN balance END) AS total_balance
                FROM ab_sales_inventory
                WHERE product_eplus_serial = ANY (%s)
                  AND balance > 0
                  AND (store_id = %s OR store_id IS NULL)
                GROUP BY product_eplus_serial
                """,
                (store_id, product_serials, store_id),
            )

            total_balance_by_serial = {}
            pos_balance_by_serial = {}
            for serial, pos_balance, total_balance in self.env.cr.fetchall():
                serial = int(serial or 0)
                if not serial:
                    continue
                pos_val = float(pos_balance or 0.0)
                total_val = float(total_balance or 0.0)
                if pos_val > 0:
                    pos_balance_by_serial[serial] = max(pos_balance_by_serial.get(serial, 0.0), pos_val)
                if total_val > 0:
                    total_balance_by_serial[serial] = max(total_balance_by_serial.get(serial, 0.0), total_val)
            return total_balance_by_serial, pos_balance_by_serial

        # No store: global only
        self.env.cr.execute(
            """
            SELECT product_eplus_serial, MAX(balance) AS balance
            FROM ab_sales_inventory
            WHERE product_eplus_serial = ANY (%s)
              AND store_id IS NULL
              AND balance > 0
            GROUP BY product_eplus_serial
            """,
            (product_serials,),
        )
        total_balance_by_serial = {int(serial): float(balance or 0.0) for serial, balance in self.env.cr.fetchall() if
                                   serial}
        return total_balance_by_serial, {}

    @api.model
    def _store_id_from_header(self, header_id):
        store_id = self.env.context.get("pos_store_id")
        if isinstance(store_id, (list, tuple)):
            store_id = store_id and store_id[0]
        try:
            store_id = int(store_id) if store_id else None
        except Exception:
            store_id = None
        if store_id:
            return store_id

        if not header_id:
            return None
        if "ab_sales_header" not in self.env.registry:
            return None
        header = self.env["ab_sales_header"].browse(int(header_id)).exists()
        return header.store_id.id if header and header.store_id else None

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
    def search_products(self, query="", limit=60, has_balance=True, has_pos_balance=False, header_id=None):
        self._require_models("ab_product", "ab_product_uom")
        Product = self.env["ab_product"]
        base_domain = [("active", "=", True)]
        raw_query = (query or "").strip()
        query_code = ""
        query_like = ""
        if raw_query:
            query_code = raw_query
            query_like = raw_query.replace("*", "%").replace(" ", "%") + "%"
        fields_list = self._safe_fields(
            "ab_product",
            [
                "name",
                "product_card_name",
                "code",
                "default_price",
                "allow_sell_fraction",
                "eplus_serial",
                "uom_id",
                "uom_category_id",
            ],
        )
        limit = int(limit or 60)
        want_balance_only = bool(has_balance)
        want_pos_balance_only = bool(has_pos_balance)

        # Avoid using ab_product.has_balance search method because it may generate
        # a very large IN-domain. Instead, fetch in chunks and filter using
        # ab_sales_inventory balances.
        chunk_size = max(200, limit * 4)
        offset = 0
        out = []
        seen_ids = set()

        store_id = self._store_id_from_header(header_id)

        def _uom_id_from_val(val):
            if isinstance(val, (list, tuple)):
                return int(val[0]) if val and val[0] else 0
            try:
                return int(val or 0)
            except Exception:
                return 0

        def _attach_uom_factors(rows):
            rows = rows or []
            uom_ids = []
            for r in rows:
                uom_ids.append(_uom_id_from_val(r.get("uom_id")))
            uom_ids = [uid for uid in set(uom_ids) if uid]
            if not uom_ids:
                return rows
            uoms = self.env["ab_product_uom"].browse(uom_ids).read(["factor"])
            factor_by_id = {int(u["id"]): float(u.get("factor") or 1.0) for u in uoms}
            for r in rows:
                uom_id = _uom_id_from_val(r.get("uom_id"))
                factor = factor_by_id.get(uom_id, 1.0)
                r["uom_factor"] = factor
                r["default_uom_factor"] = factor
            return rows

        def _run_search(search_domain, sql_filter=None):
            search_domain = self._safe_domain("ab_product", search_domain)

            if want_pos_balance_only and store_id:
                # Fast path: filter directly by store inventory, avoiding large offsets.
                params = [store_id]
                extra_where = ""
                if sql_filter:
                    extra_where = f" AND {sql_filter['where']}"
                    params.extend(sql_filter["params"])
                if want_balance_only:
                    extra_where += " AND g.balance > 0"
                params.append(limit)

                self.env.cr.execute(
                    f"""
                    SELECT
                        p.id,
                        MAX(i.balance) AS pos_balance,
                        COALESCE(MAX(g.balance), 0) AS total_balance
                    FROM ab_product p
                    JOIN ab_sales_inventory i
                      ON i.product_eplus_serial = p.eplus_serial
                     AND i.store_id = %s
                     AND i.balance > 0
                    LEFT JOIN ab_sales_inventory g
                      ON g.product_eplus_serial = p.eplus_serial
                     AND g.store_id IS NULL
                     AND g.balance > 0
                    WHERE p.active = TRUE
                      {extra_where}
                    GROUP BY p.id, p.name
                    ORDER BY p.name
                    LIMIT %s
                    """,
                    tuple(params),
                )
                rows = self.env.cr.fetchall()  # [(product_id, pos_balance, total_balance)]
                if not rows:
                    return []

                pos_balance_by_product_id = {
                    int(pid): float(pos_bal or 0.0) for pid, pos_bal, _total_bal in rows if pid
                }
                total_balance_by_product_id = {
                    int(pid): float(total_bal or 0.0) for pid, _pos_bal, total_bal in rows if pid
                }
                product_ids = [int(pid) for pid, _pos_bal, _total_bal in rows if pid]
                products = Product.browse(product_ids).read(fields_list)
                _attach_uom_factors(products)
                by_id = {p["id"]: p for p in products}
                out = []
                for pid in product_ids:
                    r = by_id.get(pid)
                    if not r:
                        continue
                    pos_balance = float(pos_balance_by_product_id.get(pid, 0.0) or 0.0)
                    total_balance = float(total_balance_by_product_id.get(pid, 0.0) or 0.0)
                    r["pos_balance"] = pos_balance
                    r["has_pos_balance"] = bool(pos_balance > 0)
                    r["balance"] = total_balance
                    r["has_balance"] = bool(total_balance > 0)
                    out.append(r)
                return out[:limit]

            offset = 0
            out = []
            seen_ids = set()
            while len(out) < limit:
                rows = Product.search_read(search_domain, fields_list, limit=chunk_size, offset=offset, order="name")
                if not rows:
                    break

                _attach_uom_factors(rows)
                serials = []
                for r in rows:
                    try:
                        serials.append(int(r.get("eplus_serial") or 0))
                    except Exception:
                        serials.append(0)

                total_balance_by_serial, pos_balance_by_serial = self._inventory_total_and_pos_balances_by_serial(
                    serials, store_id=store_id
                )

                for r in rows:
                    rid = r.get("id")
                    if not rid or rid in seen_ids:
                        continue

                    serial = 0
                    try:
                        serial = int(r.get("eplus_serial") or 0)
                    except Exception:
                        serial = 0

                    total_balance = float(total_balance_by_serial.get(serial, 0.0) or 0.0) if serial else 0.0
                    pos_balance = float(pos_balance_by_serial.get(serial, 0.0) or 0.0) if serial else 0.0
                    r["balance"] = total_balance
                    r["has_balance"] = bool(total_balance > 0)
                    r["pos_balance"] = pos_balance
                    r["has_pos_balance"] = bool(pos_balance > 0)

                    if want_balance_only and not r["has_balance"]:
                        continue
                    if want_pos_balance_only and not r["has_pos_balance"]:
                        continue

                    seen_ids.add(rid)
                    out.append(r)
                    if len(out) >= limit:
                        break

                offset += chunk_size

            return out[:limit]

        if raw_query:
            code_domain = [("code", "=ilike", query_code)] + base_domain
            code_results = _run_search(code_domain, sql_filter={"where": "p.code ILIKE %s", "params": [query_code]})
            if code_results:
                return code_results

            name_domain = [("name", "=ilike", query_like)] + base_domain
            return _run_search(name_domain, sql_filter={"where": "p.name ILIKE %s", "params": [query_like]})

        return _run_search(base_domain)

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
        default_uom_by_product = {p.id: (p.uom_id.id if p.uom_id else False) for p in products}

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
                if header.status not in ("saved", "pending"):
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
            if header.status not in ("saved", "pending"):
                create_vals["sell_price"] = default_price_by_product.get(product_id, 0.0)
            if default_uom_by_product.get(product_id):
                create_vals["uom_id"] = default_uom_by_product.get(product_id)
            create_vals = self._filter_vals("ab_sales_line", create_vals)
            new_line = SalesLine.create(create_vals)
            created += 1
            lines_to_recompute |= new_line

        # Recompute inventory JSON after applying products (if supported by the model).
        if lines_to_recompute and hasattr(lines_to_recompute, "_recompute_inventory_json"):
            lines_to_recompute._recompute_inventory_json()

        return {"created": created, "updated": updated}
