# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class AbSalesUiApiBillWizardInherit(models.TransientModel):
    _inherit = "ab_sales_ui_api"

    @api.model
    def _bill_wizard_domain(self, query=""):
        query = (query or "").strip()
        domain = fields.Domain("status", "in", ["pending", "saved"])

        if not query:
            cutoff = fields.Datetime.now() - timedelta(hours=1)
            domain &= fields.Domain("create_date", ">=", cutoff)
            return list(domain)

        query_domains = []
        if query.isdigit():
            query_num = int(query)
            query_domains.append(fields.Domain("eplus_serial", "=", query_num))
            query_domains.append(fields.Domain("id", "=", query_num))

        Product = self.env["ab_product"]
        product_domain = fields.Domain("name", "ilike", query) | fields.Domain("code", "ilike", query)
        if "product_card_name" in Product._fields:
            product_domain |= fields.Domain("product_card_name", "ilike", query)
        product_ids = Product.search(list(product_domain), limit=120).ids
        if product_ids:
            query_domains.append(fields.Domain("line_ids.product_id", "in", product_ids))

        if not query_domains:
            domain &= fields.Domain("id", "=", 0)
            return list(domain)

        search_domain = query_domains[0]
        for clause in query_domains[1:]:
            search_domain |= clause
        domain &= search_domain
        return list(domain)

    @api.model
    def _bill_wizard_header_payload(self, header):
        return {
            "id": int(header.id),
            "eplus_serial": int(header.eplus_serial or 0),
            "status": header.status or "",
            "store_id": header.store_id.id if header.store_id else False,
            "store_name": header.store_id.display_name if header.store_id else "",
            "customer_name": (header.bill_customer_name or "").strip() or (header.customer_id.display_name or ""),
            "customer_phone": (header.bill_customer_phone or "").strip(),
            "number_of_products": int(header.number_of_products or 0),
            "total_price": float(header.total_price or 0.0),
            "total_net_amount": float(header.total_net_amount or 0.0),
            "notes": (header.description or "").strip(),
            "create_date": header.create_date,
            "can_return": bool(header.eplus_serial and header.status in ("pending", "saved")),
        }

    @api.model
    def _bill_wizard_get_readable_header(self, header_id):
        try:
            header_id = int(header_id or 0)
        except Exception:
            header_id = 0
        if not header_id:
            raise UserError("Invalid bill id.")

        header = self.env["ab_sales_header"].browse(header_id).exists()
        if not header:
            raise UserError("Bill not found.")
        header.check_access_rights("read")
        header.check_access_rule("read")
        return header

    @api.model
    def bill_wizard_search(self, query="", limit=40):
        domain = self._bill_wizard_domain(query=query)
        limit = max(1, min(200, int(limit or 40)))
        headers = self.env["ab_sales_header"].search(domain, order="create_date desc, id desc", limit=limit)
        return {
            "items": [self._bill_wizard_header_payload(h) for h in headers],
            "query": (query or "").strip(),
            "is_search": bool((query or "").strip()),
        }

    @api.model
    def bill_wizard_details(self, header_id):
        header = self._bill_wizard_get_readable_header(header_id)
        lines = self.env["ab_sales_line"].search([("header_id", "=", header.id)], order="id asc")
        line_items = []
        for line in lines:
            line_items.append(
                {
                    "line_id": int(line.id),
                    "product_id": line.product_id.id if line.product_id else False,
                    "product_name": line.product_id.display_name if line.product_id else "",
                    "product_code": line.product_code or "",
                    "qty": float(line.qty or 0.0),
                    "sell_price": float(line.sell_price or 0.0),
                    "net_amount": float(line.net_amount or 0.0),
                    "balance": float(line.balance or 0.0),
                    "unavailable_reason": line.unavailable_reason or "",
                    "unavailable_reason_other": line.unavailable_reason_other or "",
                }
            )

        payload = self._bill_wizard_header_payload(header)
        payload["customer_address"] = (header.bill_customer_address or "").strip()
        payload["lines"] = line_items
        return payload

    @api.model
    def bill_wizard_update_notes(self, header_id, notes=""):
        header = self._bill_wizard_get_readable_header(header_id)
        clean_notes = (notes or "").strip()
        header.sudo().write({"description": clean_notes})
        return self._bill_wizard_header_payload(header.sudo())

    @api.model
    def bill_wizard_open_return_action(self, header_id):
        header = self._bill_wizard_get_readable_header(header_id)
        if not header.eplus_serial:
            raise UserError("This bill has no ePlus serial.")
        try:
            return header.action_open_sales_return()
        except AccessError:
            raise UserError("You do not have access to sales return yet.")
