from typing import Any, Dict

from odoo import http
from odoo.http import request


class ReactDemoController(http.Controller):
    @http.route("/react/demo", type="http", auth="user", website=True)
    def react_demo(self, **kwargs):
        """Render the React host page inside the Odoo session."""
        return request.render("react_embed_demo.react_page", {})

    # ------------------------------ Data ------------------------------ #
    @staticmethod
    def _json_payload() -> Dict[str, Any]:
        """Safe accessor for request.jsonrequest to keep linters happy."""
        return getattr(request, "jsonrequest", None) or {}

    @http.route("/react/pos/data", type="json", auth="user", csrf=False)
    def react_pos_data(self, **kwargs):
        """Return lightweight POS payload: products, customers, stores."""
        payload = self._json_payload()
        term = payload.get("term")

        Product = request.env["ab_product"].sudo()
        Customer = request.env["ab_customer"].sudo()
        Store = request.env["ab_store"].sudo()

        product_domain = [("active", "=", True), ("allow_sale", "=", True)]
        customer_domain = [("active", "=", True)]
        store_domain = [("active", "=", True), ("allow_sale", "=", True)]

        if term:
            product_domain += ["|", ("product_card_name", "ilike", term), ("code", "ilike", term)]
            customer_domain += [
                "|",
                ("name", "ilike", term),
                "|",
                ("mobile_phone", "ilike", term),
                ("code", "ilike", term),
            ]

        products = Product.search(product_domain, limit=120)
        customers = Customer.search(customer_domain, limit=80)
        stores = Store.search(store_domain, limit=40)

        def _serialize_product(p):
            return {
                "id": p.id,
                "name": p.product_card_name or p.name,
                "code": p.code,
                "price": p.default_price or 0.0,
                "uom": p.unit_s_id.name if p.unit_s_id else "",
            }

        def _serialize_customer(c):
            return {
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "mobile": c.mobile_phone,
            }

        def _serialize_store(s):
            return {
                "id": s.id,
                "name": s.name,
                "code": s.code,
            }

        return {
            "products": [_serialize_product(p) for p in products],
            "customers": [_serialize_customer(c) for c in customers],
            "stores": [_serialize_store(s) for s in stores],
        }

    @http.route("/react/pos/submit", type="json", auth="user", csrf=False)
    def react_pos_submit(self, **kwargs):
        """Create a minimal ab_sales_header + ab_sales_line set."""
        payload = self._json_payload()
        store_id = int(payload.get("store_id") or 0)
        customer_id = int(payload.get("customer_id") or 0) or False
        note = payload.get("note") or ""
        lines = payload.get("lines") or []

        if not store_id:
            return {"error": "Store is required."}
        if not lines:
            return {"error": "Add at least one product line."}

        line_commands = []
        for idx, line in enumerate(lines, start=1):
            product_id = int(line.get("product_id") or 0)
            qty = float(line.get("qty") or 0)
            price = float(line.get("price") or 0.0)
            discount = float(line.get("discount") or 0.0)

            if not product_id or qty <= 0:
                return {"error": f"Line {idx}: product and qty are required."}

            line_commands.append(
                (
                    0,
                    0,
                    {
                        "product_id": product_id,
                        "qty_str": str(qty),
                        "sell_price": price,
                        "disc_percent": discount,
                    },
                )
            )

        header_vals = {
            "store_id": store_id,
            "customer_id": customer_id,
            "description": note,
            "status": "saved",  # prevent sell_price compute from overriding manual price
            "line_ids": line_commands,
        }

        Header = request.env["ab_sales_header"].sudo()
        header = Header.create(header_vals)

        return {
            "header_id": header.id,
            "number_of_products": header.number_of_products,
            "total": header.total_price,
        }
