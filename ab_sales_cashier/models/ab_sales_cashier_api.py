# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class AbSalesCashierApi(models.TransientModel):
    _name = "ab_sales_cashier_api"
    _description = "Sales Cashier API"

    _POLL_MIN_PARAM = "ab_sales.cashier_poll_min_seconds"
    _POLL_MAX_PARAM = "ab_sales.cashier_poll_max_seconds"

    @api.model
    def _require_cashier_access(self):
        user = self.env.user
        if (
            user.has_group("base.group_system")
            or user.has_group("ab_sales.group_ab_sales_manager")
            or user.has_group("ab_sales.group_ab_sales_cashier")
        ):
            return
        raise AccessError(_("You do not have access to the cashier screen."))

    @api.model
    def _safe_int(self, value, default=0):
        try:
            return int(value)
        except Exception:
            return default

    @api.model
    def _poll_range_seconds(self):
        params = self.env["ir.config_parameter"].sudo()
        min_seconds = self._safe_int(params.get_param(self._POLL_MIN_PARAM, "5"), 5)
        max_seconds = self._safe_int(params.get_param(self._POLL_MAX_PARAM, "20"), 20)
        min_seconds = max(2, min_seconds)
        max_seconds = max(min_seconds, min(120, max_seconds))
        return min_seconds, max_seconds

    @api.model
    def _extract_optional_payment_method(self, header):
        for field_name in ("payment_method_id", "payment_method", "payment_type", "payment_mode"):
            if field_name not in header._fields:
                continue
            value = header[field_name]
            if not value:
                continue
            if isinstance(value, models.BaseModel):
                return value.display_name
            return str(value)
        return ""

    @api.model
    def _header_summary(self, header):
        header = header.sudo()
        customer_name = (
            header.bill_customer_name
            or (header.customer_id.display_name if header.customer_id else "")
            or header.new_customer_name
            or ""
        )
        customer_phone = (
            header.bill_customer_phone
            or header.customer_phone
            or header.customer_mobile
            or header.new_customer_phone
            or ""
        )
        amount = float(header.total_net_amount or header.total_price or 0.0)
        return {
            "id": int(header.id),
            "invoice_number": int(header.eplus_serial or header.id),
            "status": header.status or "",
            "create_date": header.create_date,
            "write_date": header.write_date,
            "customer_name": customer_name,
            "customer_phone": customer_phone,
            "total_amount": amount,
            "item_count": int(header.number_of_products or len(header.line_ids)),
            "store_name": header.store_id.display_name if header.store_id else "",
            "note": header.description or "",
            "payment_method": self._extract_optional_payment_method(header),
        }

    @api.model
    def _line_payload(self, line):
        return {
            "id": int(line.id),
            "product_name": line.product_id.display_name if line.product_id else "",
            "product_code": line.product_code or (line.product_id.code if line.product_id else ""),
            "qty": float(line.qty or 0.0),
            "qty_str": line.qty_str or "",
            "uom_name": line.uom_id.name if line.uom_id else "",
            "sell_price": float(line.sell_price or 0.0),
            "net_amount": float(line.net_amount or 0.0),
        }

    @api.model
    def get_cashier_bootstrap(self):
        self._require_cashier_access()
        min_seconds, max_seconds = self._poll_range_seconds()
        printer = {}
        if "ab_sales_ui_api" in self.env.registry:
            printer = self.env["ab_sales_ui_api"].sudo().get_printer_settings()
        return {
            "branch_name": self.env.company.display_name or self.env.company.name or "",
            "device_name": self.env.user.name or "",
            "poll_min_seconds": min_seconds,
            "poll_max_seconds": max_seconds,
            "printer_name": printer.get("printer_name", ""),
            "receipt_header": printer.get("receipt_header", ""),
            "receipt_footer": printer.get("receipt_footer", ""),
            "server_time": fields.Datetime.now(),
        }

    @api.model
    def get_pending_invoices(self, limit=300):
        self._require_cashier_access()
        limit = self._safe_int(limit, 300)
        limit = max(20, min(2000, limit))
        headers = self.env["ab_sales_header"].search(
            [("status", "=", "pending")],
            order="create_date desc, id desc",
            limit=limit,
        )
        payload = [self._header_summary(header) for header in headers]
        return {
            "invoices": payload,
            "total_pending": len(payload),
            "server_time": fields.Datetime.now(),
        }

    @api.model
    def get_invoice_snapshot(self, invoice_id):
        self._require_cashier_access()
        invoice_id = self._safe_int(invoice_id, 0)
        if not invoice_id:
            raise UserError(_("Invalid invoice id."))
        header = self.env["ab_sales_header"].browse(invoice_id).exists()
        if not header:
            raise UserError(_("Invoice not found."))
        lines = header.line_ids.sorted(key=lambda line: line.id)
        snapshot = self._header_summary(header)
        snapshot["lines"] = [self._line_payload(line) for line in lines]
        snapshot["line_count"] = len(snapshot["lines"])
        return snapshot

    @api.model
    def save_pending_invoice(self, invoice_id, request_id=None):
        self._require_cashier_access()
        invoice_id = self._safe_int(invoice_id, 0)
        if not invoice_id:
            raise UserError(_("Invalid invoice id."))

        self.env.cr.execute(
            "SELECT status FROM ab_sales_header WHERE id = %s FOR UPDATE",
            (invoice_id,),
        )
        row = self.env.cr.fetchone()
        if not row:
            raise UserError(_("Invoice not found."))

        current_status = row[0] or ""
        if current_status == "saved":
            return {
                "status": "already_saved",
                "invoice_id": invoice_id,
                "request_id": request_id or "",
                "saved_at": fields.Datetime.now(),
            }
        if current_status != "pending":
            return {
                "status": "invalid_status",
                "invoice_id": invoice_id,
                "request_id": request_id or "",
                "current_status": current_status,
            }

        header = self.env["ab_sales_header"].sudo().browse(invoice_id).exists()
        if not header:
            raise UserError(_("Invoice not found."))
        header.write({"status": "saved"})
        return {
            "status": "saved",
            "invoice_id": invoice_id,
            "request_id": request_id or "",
            "saved_at": fields.Datetime.now(),
        }
