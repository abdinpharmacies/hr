# -*- coding: utf-8 -*-

import math
import textwrap
from datetime import datetime, time, timedelta
from html import escape as html_escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class AbSalesUiApiBillWizardInherit(models.TransientModel):
    _inherit = "ab_sales_ui_api"

    @api.model
    def _bill_wizard_like(self, value):
        value = " ".join(str(value or "").strip().split())
        if not value:
            return ""
        return "%" + value.replace("*", "%").replace(" ", "%") + "%"

    @api.model
    def _bill_wizard_domain(self, product_query="", customer_query="", date_start=False, date_end=False, eplus_serial=""):
        domain = fields.Domain("status", "in", ["pending", "saved"])
        is_search = False

        product_query = " ".join(str(product_query or "").strip().split())
        if product_query:
            is_search = True
            query_like = self._bill_wizard_like(product_query)
            Product = self.env["ab_product"]
            product_domain = fields.Domain("code", "=ilike", product_query) | fields.Domain("name", "=ilike", query_like)
            if "product_card_name" in Product._fields:
                product_domain |= fields.Domain("product_card_name", "=ilike", query_like)
            product_ids = Product.search(list(product_domain), limit=400).ids
            if not product_ids:
                domain &= fields.Domain("id", "=", 0)
            else:
                domain &= fields.Domain("line_ids.product_id", "in", product_ids)

        customer_query = " ".join(str(customer_query or "").strip().split())
        if customer_query:
            is_search = True
            customer_like = self._bill_wizard_like(customer_query)
            customer_domain = (
                fields.Domain("bill_customer_name", "=ilike", customer_like)
                | fields.Domain("new_customer_name", "=ilike", customer_like)
                | fields.Domain("bill_customer_phone", "=ilike", customer_like)
                | fields.Domain("new_customer_phone", "=ilike", customer_like)
                | fields.Domain("customer_id.name", "=ilike", customer_like)
                | fields.Domain("customer_id.mobile_phone", "=ilike", customer_like)
                | fields.Domain("customer_id.work_phone", "=ilike", customer_like)
                | fields.Domain("customer_id.delivery_phone", "=ilike", customer_like)
            )
            domain &= customer_domain

        eplus_serial = str(eplus_serial or "").strip()
        if eplus_serial:
            is_search = True
            if not eplus_serial.isdigit():
                domain &= fields.Domain("id", "=", 0)
            else:
                domain &= fields.Domain("eplus_serial", "=", int(eplus_serial))

        start_date = False
        end_date = False
        if date_start:
            try:
                start_date = fields.Date.to_date(date_start)
            except Exception:
                start_date = False
        if date_end:
            try:
                end_date = fields.Date.to_date(date_end)
            except Exception:
                end_date = False

        if start_date or end_date:
            is_search = True
        if start_date and end_date and end_date < start_date:
            start_date, end_date = end_date, start_date
        if start_date:
            domain &= fields.Domain("create_date", ">=", datetime.combine(start_date, time.min))
        if end_date:
            domain &= fields.Domain("create_date", "<=", datetime.combine(end_date, time.max))

        if not is_search:
            cutoff = fields.Datetime.now() - timedelta(hours=1)
            domain &= fields.Domain("create_date", ">=", cutoff)
        return list(domain), is_search

    @api.model
    def _bill_wizard_compact_money(self, value):
        try:
            parsed = float(value or 0.0)
        except Exception:
            parsed = 0.0
        text = f"{parsed:.2f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"

    @api.model
    def _bill_wizard_align_pair(self, left, right, width):
        width = max(20, int(width or 48))
        left_text = str(left or "")
        right_text = str(right or "")
        max_right = max(1, width - 12)
        if len(right_text) > max_right:
            right_text = right_text[:max_right]
        max_left = max(1, width - len(right_text) - 1)
        if len(left_text) > max_left:
            left_text = left_text[:max_left]
        spaces = max(1, width - len(left_text) - len(right_text))
        return f"{left_text}{' ' * spaces}{right_text}"

    @api.model
    def _bill_wizard_truncate(self, value, max_len):
        text = str(value or "")
        max_len = int(max_len or 0)
        if max_len <= 0:
            return ""
        if len(text) <= max_len:
            return text
        if max_len <= 3:
            return text[:max_len]
        return text[: max_len - 3] + "..."

    @api.model
    def _bill_wizard_build_print_text(
        self,
        header,
        lines,
        print_format="a4",
        receipt_header="",
        receipt_footer="",
    ):
        width = 80 if print_format == "a4" else 48
        divider = "." * width
        out = []
        header_text = (receipt_header or "").strip()
        footer_text = (receipt_footer or "").strip()
        date_local = ""
        if header.create_date:
            dt_local = fields.Datetime.context_timestamp(self, header.create_date)
            date_local = dt_local.strftime("%Y-%m-%d %H:%M:%S")

        customer_name = (header.bill_customer_name or "").strip() or (header.customer_id.display_name or "")
        qty_col = 5 if width <= 48 else 9
        price_col = 6 if width <= 48 else 9
        total_col = 6 if width <= 48 else 9
        gaps = 3
        item_col = max(12, width - qty_col - price_col - total_col - gaps)

        def _line_with_amounts(item_label, qty_value="", price_value="", total_value=""):
            return (
                str(item_label or "")[:item_col].ljust(item_col)
                + " "
                + str(qty_value or "")[:qty_col].rjust(qty_col)
                + " "
                + str(price_value or "")[:price_col].rjust(price_col)
                + " "
                + str(total_value or "")[:total_col].rjust(total_col)
            )

        if header_text:
            for header_line in header_text.splitlines():
                clean_line = str(header_line or "").strip()
                out.append(clean_line.center(width) if clean_line else "")
            out.append(divider)
        out.append(self._bill_wizard_align_pair("Date", date_local, width))
        out.append(self._bill_wizard_align_pair("Bill", str(header.eplus_serial or header.id or ""), width))
        out.append(self._bill_wizard_align_pair("Store", header.store_id.display_name if header.store_id else "", width))
        if customer_name:
            out.append(self._bill_wizard_align_pair("Customer", customer_name, width))
        if header.create_uid:
            out.append(self._bill_wizard_align_pair("Employee", str(header.create_uid.id), width))
        out.append(divider)
        out.append(_line_with_amounts("Item", "Qty", "Price", "Total"))
        out.append(divider)

        total_value = 0.0
        for line in lines:
            qty = float(line.qty or 0.0)
            price = float(line.sell_price or 0.0)
            line_total = float(line.net_amount or (qty * price))
            total_value += line_total
            product_name = (line.product_id.display_name or "").strip()
            product_code = (line.product_code or (line.product_id.code if line.product_id else "") or "").strip()
            wrapped_name = textwrap.wrap(product_name, width=item_col) if product_name else [""]
            if len(wrapped_name) > 3:
                wrapped_name = wrapped_name[:3]
                wrapped_name[-1] = self._bill_wizard_truncate(wrapped_name[-1], item_col)
            qty_text = self._bill_wizard_compact_money(qty)
            price_text = self._bill_wizard_compact_money(price)
            total_text = self._bill_wizard_compact_money(line_total)
            out.append(_line_with_amounts(wrapped_name[0], qty_text, price_text, total_text))
            for chunk in wrapped_name[1:]:
                out.append(str(chunk or "")[:item_col])
            if product_code:
                out.append(product_code[:width])
            if line.products_not_exist:
                warn = "Sold without balance"
                out.append(warn[:width])
            out.append("")

        out.append(divider)
        out.append(self._bill_wizard_align_pair("Items", str(len(lines)), width))
        out.append(self._bill_wizard_align_pair("Total", self._bill_wizard_compact_money(total_value), width))
        if footer_text:
            out.append(divider)
            out.extend(footer_text.splitlines())
        return "\n".join(out).strip()

    @api.model
    def _bill_wizard_build_print_html(
        self,
        header,
        lines,
        print_format="pos_80mm",
        receipt_header="",
        receipt_footer="",
        printer_name="",
    ):
        is_pos = str(print_format or "").strip() == "pos_80mm"
        page_size = "80mm auto" if is_pos else "A4 portrait"
        page_margin = "4mm" if is_pos else "10mm"
        body_width = "80mm" if is_pos else "210mm"
        customer_name = (header.bill_customer_name or "").strip() or (header.customer_id.display_name or "")
        customer_phone = (
            (header.bill_customer_phone or "").strip()
            or (header.new_customer_phone or "").strip()
            or (header.customer_mobile or "").strip()
            or (header.customer_phone or "").strip()
        )
        customer_address = (
            (header.bill_customer_address or "").strip()
            or (header.invoice_address or "").strip()
            or (header.customer_address or "").strip()
            or (header.new_customer_address or "").strip()
        )
        date_local = ""
        if header.create_date:
            dt_local = fields.Datetime.context_timestamp(self, header.create_date)
            date_local = dt_local.strftime("%Y-%m-%d %H:%M:%S")

        subtotal = 0.0
        rows = []
        for line in lines:
            qty = float(line.qty or 0.0)
            price = float(line.sell_price or 0.0)
            line_total = float(line.net_amount or (qty * price))
            subtotal += line_total
            product_name = (line.product_id.display_name or "").strip() if line.product_id else ""
            product_code = (line.product_code or (line.product_id.code if line.product_id else "") or "").strip()
            rows.append(
                f"""
                <tr>
                    <td class="col-item">
                        <div class="item-name">{html_escape(product_name)}</div>
                        <div class="item-code">{html_escape(product_code)}</div>
                    </td>
                    <td class="col-qty">{html_escape(self._bill_wizard_compact_money(qty))}</td>
                    <td class="col-price">{html_escape(self._bill_wizard_compact_money(price))}</td>
                    <td class="col-total">{html_escape(self._bill_wizard_compact_money(line_total))}</td>
                </tr>
                """
            )

        lines_html = "\n".join(rows)
        total_text = self._bill_wizard_compact_money(subtotal)
        title_html = html_escape(receipt_header or "Sales Receipt")
        footer_html = html_escape(receipt_footer or "Thank you.").replace("\n", "<br/>")
        printer_html = html_escape(printer_name or "")
        store_name = html_escape(header.store_id.display_name if header.store_id else "")
        serial_text = html_escape(str(header.eplus_serial or header.id or ""))
        date_html = html_escape(date_local)
        customer_name_html = html_escape(customer_name)
        customer_phone_html = html_escape(customer_phone)
        customer_address_html = html_escape(customer_address)

        return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<meta http-equiv="X-UA-Compatible" content="IE=edge"/>
<title>{title_html}</title>
<style>
    @page {{
        size: {page_size};
        margin: {page_margin};
    }}
    html, body {{
        margin: 0;
        padding: 0;
        width: {body_width};
        height: auto;
    }}
    body {{
        font-family: "Courier New", monospace;
        font-size: 11px;
        color: #111;
    }}
    .receipt {{
        width: 100%;
    }}
    .receipt-header {{
        text-align: center;
        font-size: 14px;
        font-weight: 700;
        margin-bottom: 4px;
    }}
    .meta {{
        font-size: 10px;
        display: flex;
        flex-direction: column;
        gap: 2px;
        margin-bottom: 6px;
    }}
    .meta-row {{
        display: flex;
        justify-content: space-between;
        gap: 6px;
    }}
    .divider {{
        border-top: 1px dashed #333;
        margin: 6px 0;
    }}
    table {{
        width: 100%;
        border-collapse: collapse;
    }}
    th, td {{
        font-size: 10px;
        padding: 2px 0;
        vertical-align: top;
    }}
    th {{
        text-align: left;
        font-weight: 700;
        border-bottom: 1px solid #333;
        padding-bottom: 4px;
    }}
    .col-item {{ width: 48%; }}
    .col-qty {{ width: 12%; text-align: right; }}
    .col-price {{ width: 18%; text-align: right; }}
    .col-total {{ width: 22%; text-align: right; }}
    .item-name {{ font-weight: 600; }}
    .item-code {{ font-size: 9px; color: #555; }}
    .totals {{
        margin-top: 6px;
        font-size: 11px;
    }}
    .total-row {{
        display: flex;
        justify-content: space-between;
        gap: 6px;
        margin: 2px 0;
    }}
    .total-row.bold {{
        font-weight: 700;
        font-size: 12px;
    }}
    .receipt-footer {{
        text-align: center;
        margin-top: 10px;
        font-size: 10px;
    }}
</style>
</head>
<body>
    <div class="receipt">
        <div class="receipt-header">{title_html}</div>
        <div class="meta">
            <div class="meta-row"><span>Date</span><span>{date_html}</span></div>
            <div class="meta-row"><span>Bill</span><span>{serial_text}</span></div>
            <div class="meta-row"><span>Store</span><span>{store_name}</span></div>
            {"<div class=\"meta-row\"><span>Customer</span><span>%s</span></div>" % customer_name_html if customer_name else ""}
            {"<div class=\"meta-row\"><span>Phone</span><span>%s</span></div>" % customer_phone_html if customer_phone else ""}
            {"<div class=\"meta-row\"><span>Address</span><span>%s</span></div>" % customer_address_html if customer_address else ""}
            {"<div class=\"meta-row\"><span>Printer</span><span>%s</span></div>" % printer_html if printer_name else ""}
        </div>
        <div class="divider"></div>
        <table>
            <thead>
                <tr>
                    <th>Item</th>
                    <th class="col-qty">Qty</th>
                    <th class="col-price">Price</th>
                    <th class="col-total">Total</th>
                </tr>
            </thead>
            <tbody>
                {lines_html}
            </tbody>
        </table>
        <div class="divider"></div>
        <div class="totals">
            <div class="total-row"><span>Items</span><span>{len(lines)}</span></div>
            <div class="total-row bold"><span>Total</span><span>{html_escape(total_text)}</span></div>
        </div>
        <div class="receipt-footer">{footer_html}</div>
    </div>
</body>
</html>"""

    @api.model
    def _bill_wizard_prepare_print_content(self, header_id, print_format="a4"):
        header = self._bill_wizard_get_readable_header(header_id)
        lines = self.env["ab_sales_line"].search([("header_id", "=", header.id)], order="id asc")
        if not lines:
            raise UserError(_("No lines to print."))

        fmt = "pos_80mm" if str(print_format or "").strip() == "pos_80mm" else "a4"
        settings = self.get_printer_settings()
        content = self._bill_wizard_build_print_text(
            header=header,
            lines=lines,
            print_format=fmt,
            receipt_header=settings.get("receipt_header") or "Sales Receipt",
            receipt_footer=settings.get("receipt_footer") or "Thank you.",
        )
        return header, lines, fmt, settings, content

    @api.model
    def _bill_wizard_header_payload(self, header):
        customer_name = (header.bill_customer_name or "").strip() or (header.customer_id.display_name or "")
        customer_phone = (
            (header.bill_customer_phone or "").strip()
            or (header.new_customer_phone or "").strip()
            or (header.customer_mobile or "").strip()
            or (header.customer_phone or "").strip()
        )
        customer_address = (
            (header.bill_customer_address or "").strip()
            or (header.invoice_address or "").strip()
            or (header.customer_address or "").strip()
            or (header.new_customer_address or "").strip()
        )
        return {
            "id": int(header.id),
            "eplus_serial": int(header.eplus_serial or 0),
            "status": header.status or "",
            "store_id": header.store_id.id if header.store_id else False,
            "store_name": header.store_id.display_name if header.store_id else "",
            "customer_name": customer_name,
            "customer_phone": customer_phone,
            "customer_address": customer_address,
            "number_of_products": int(header.number_of_products or 0),
            "total_price": float(header.total_price or 0.0),
            "total_net_amount": float(header.total_net_amount or 0.0),
            "notes": (header.description or "").strip(),
            "create_date": header.create_date,
            "created_uid": (
                f"{header.create_uid.display_name} ({header.create_uid.id})"
                if header.create_uid
                else ""
            ),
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
    def bill_wizard_search(
        self,
        product_query="",
        customer_query="",
        date_start=False,
        date_end=False,
        eplus_serial="",
        page=1,
        per_page=20,
        query="",
        limit=0,
    ):
        legacy_query = (query or "").strip()
        if legacy_query and not any([product_query, customer_query, date_start, date_end, eplus_serial]):
            if legacy_query.isdigit():
                eplus_serial = legacy_query
            else:
                product_query = legacy_query

        domain, is_search = self._bill_wizard_domain(
            product_query=product_query,
            customer_query=customer_query,
            date_start=date_start,
            date_end=date_end,
            eplus_serial=eplus_serial,
        )
        per_page = 20
        try:
            page = int(page or 1)
        except Exception:
            page = 1
        page = max(page, 1)

        Header = self.env["ab_sales_header"]
        total_count = Header.search_count(domain)
        page_count = max(1, int(math.ceil(total_count / float(per_page)))) if total_count else 1
        if page > page_count:
            page = page_count
        offset = (page - 1) * per_page if total_count else 0

        headers = Header.search(domain, order="create_date desc, id desc", limit=per_page, offset=offset)
        return {
            "items": [self._bill_wizard_header_payload(h) for h in headers],
            "is_search": bool(is_search),
            "filters": {
                "product_query": (product_query or "").strip(),
                "customer_query": (customer_query or "").strip(),
                "date_start": date_start or False,
                "date_end": date_end or False,
                "eplus_serial": (eplus_serial or "").strip(),
            },
            "pagination": {
                "page": page,
                "per_page": per_page,
                "page_count": page_count,
                "total_count": total_count,
            },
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
                    "product_code": line.product_code or (line.product_id.code if line.product_id else ""),
                    "qty": float(line.qty or 0.0),
                    "sell_price": float(line.sell_price or 0.0),
                    "net_amount": float(line.net_amount or 0.0),
                    "balance": float(line.balance or 0.0),
                    "unavailable_reason": line.unavailable_reason or "",
                    "unavailable_reason_other": line.unavailable_reason_other or "",
                    "sold_without_balance": bool(line.products_not_exist),
                }
            )

        payload = self._bill_wizard_header_payload(header)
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

    @api.model
    def bill_wizard_render_print_text(self, header_id, print_format="a4"):
        _header, _lines, fmt, _settings, content = self._bill_wizard_prepare_print_content(
            header_id=header_id,
            print_format=print_format,
        )
        return {
            "ok": True,
            "content": content,
            "print_format": fmt,
        }

    @api.model
    def bill_wizard_direct_print(self, header_id, print_format="a4", printer_name=""):
        header, lines, fmt, settings, content = self._bill_wizard_prepare_print_content(
            header_id=header_id,
            print_format=print_format,
        )
        user_prefs = self._bill_wizard_get_user_print_preferences()
        selected_printer = str(
            printer_name
            or user_prefs.get("printer_name")
            or settings.get("printer_name")
            or ""
        ).strip()
        if fmt == "pos_80mm":
            html_content = self._bill_wizard_build_print_html(
                header=header,
                lines=lines,
                print_format=fmt,
                receipt_header=settings.get("receipt_header") or "Sales Receipt",
                receipt_footer=settings.get("receipt_footer") or "Thank you.",
                printer_name=selected_printer,
            )
            self._direct_print_html(html_content, printer_name=selected_printer)
        else:
            self._direct_print_text(content, printer_name=selected_printer)
        return {
            "ok": True,
            "printer_name": selected_printer,
            "print_format": fmt,
        }
