# -*- coding: utf-8 -*-

from datetime import datetime
from typing import NamedTuple

from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import AccessError, UserError


class ReceiptPayments(NamedTuple):
    refund: bool
    lines: tuple


class AbSalesCashierApi(models.TransientModel):
    _name = "ab_sales_cashier_api"
    _description = "Sales Cashier API"

    _POLL_MIN_PARAM = "ab_sales.cashier_poll_min_seconds"
    _POLL_MAX_PARAM = "ab_sales.cashier_poll_max_seconds"

    @api.model
    def _cashier_requires_pin_login(self):
        return False

    @api.model
    def _has_cashier_access(self):
        user = self.env.user
        return (
            user.has_group("base.group_system")
            or user.has_group("ab_sales.group_ab_sales_manager")
            or user.has_group("ab_sales.group_ab_sales_cashier")
        )

    @api.model
    def _require_cashier_access(self):
        if not self._has_cashier_access():
            raise AccessError(_("You do not have access to the cashier screen."))

    @api.model
    def _require_cashier_entry_access(self):
        if not (self._cashier_requires_pin_login() and self.env.user.has_group("base.group_user")):
            self._require_cashier_access()

    @api.model
    def _safe_int(self, value, default=0):
        try:
            return int(value)
        except Exception:
            return default

    @api.model
    def _safe_float(self, value, default=0.0):
        try:
            return float(value)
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
    def _serialize_datetime(self, value):
        if not value:
            return False
        if isinstance(value, datetime):
            return fields.Datetime.to_string(value)
        return str(value)

    @api.model
    def _store_domain_for_cashier(self, profile=False):
        header_model = self.env["ab_sales_header"]
        domain = [("allow_sale", "=", True)]
        allowed_store_ids = header_model._get_allowed_store_ids()
        if allowed_store_ids:
            domain.append(("id", "in", allowed_store_ids))
        return domain

    @api.model
    def _default_store_id_for_cashier(self, profile=False):
        return self._safe_int(self.env["ab_sales_header"]._get_default_store_id(), 0)

    @api.model
    def _get_cashier_store_settings(self, profile=False, session=False):
        Store = self.env["ab_store"].sudo()
        stores = Store.search(self._store_domain_for_cashier(profile=profile))
        allowed_store_ids = stores.ids
        default_store_id = self._safe_int(self._default_store_id_for_cashier(profile=profile), 0)
        if default_store_id and default_store_id not in allowed_store_ids:
            default_store_id = 0
        return {
            "allowed_store_ids": [int(x) for x in allowed_store_ids],
            "default_store_id": default_store_id,
        }

    @api.model
    def _get_pos_hr_api(self):
        raise UserError(_("Cashier PIN login requires the Employee Access Sales module."))

    @api.model
    def _coerce_cashier_session(self, session_token=False, states=None, required=True):
        return False

    @api.model
    def _ensure_cashier_pin_access(self, session):
        return False

    @api.model
    def _resolve_cashier_context(self, session_token=False, store_id=None, require_connection=False):
        store = self._coerce_store(
            store_id=store_id,
            required=True,
            require_connection=require_connection,
            profile=False,
        )
        return False, False, store

    @api.model
    def _cashier_bootstrap_payload(self, session=False, profile=False):
        min_seconds, max_seconds = self._poll_range_seconds()
        printer = {}
        if "ab_sales_ui_api" in self.env.registry:
            printer = self.env["ab_sales_ui_api"].sudo().get_printer_settings()
        store_settings = self._get_cashier_store_settings(profile=profile, session=session)
        return {
            "branch_name": self.env.company.display_name or self.env.company.name or "",
            "device_name": self.env.user.name or "",
            "poll_min_seconds": min_seconds,
            "poll_max_seconds": max_seconds,
            "printer_name": printer.get("printer_name", ""),
            "receipt_header": printer.get("receipt_header", ""),
            "receipt_footer": printer.get("receipt_footer", ""),
            "allowed_store_ids": store_settings["allowed_store_ids"],
            "default_store_id": store_settings["default_store_id"] or False,
            "require_pin_login": self._cashier_requires_pin_login(),
            "server_time": fields.Datetime.now(),
        }

    @api.model
    def _coerce_store(self, store_id=None, required=False, require_connection=False, profile=False):
        Store = self.env["ab_store"].sudo()
        domain = self._store_domain_for_cashier(profile=profile)
        parsed_store_id = self._safe_int(store_id, 0)

        store = Store.browse()
        if parsed_store_id:
            store = Store.search(domain + [("id", "=", parsed_store_id)], limit=1)
        else:
            default_store_id = self._safe_int(self._default_store_id_for_cashier(profile=profile), 0)
            if default_store_id:
                store = Store.search(domain + [("id", "=", default_store_id)], limit=1)

        if required and not store:
            raise UserError(_("No sales store is available for cashier."))

        return store

    @api.model
    def _normalize_document_type(self, document_type):
        value = str(document_type or "sale").strip().lower()
        return "return" if value == "return" else "sale"

    @api.model
    def _arabic_char_count(self, text):
        return sum(1 for ch in str(text or "") if "\u0600" <= ch <= "\u06FF")

    @api.model
    def _mojibake_penalty(self, text):
        s = str(text or "")
        penalty = 0
        for token in ("Ù", "Ø", "Ã", "Â", "\ufffd", "�"):
            penalty += s.count(token) * 3
        for token in (
                "ط¢", "ط§", "ط¹", "ط¨", "طھ", "ط«", "ط­", "ط®", "ط¯", "ط°", "ط±", "ط²", "ط³", "ط´",
                "طµ", "ط¶", "ط·", "ط¸", "طº", "ظ„", "ظ…", "ظ†", "ظٹ", "ظ‡", "آ",
        ):
            penalty += s.count(token)
        for ch in ("€", "¢", "™"):
            penalty += s.count(ch) * 2
        return penalty

    @api.model
    def _repair_arabic_mojibake(self, value):
        text = str(value or "").strip()
        if not text:
            return ""

        candidates = [text]
        transforms = (
            ("cp1256", "utf-8"),
            ("latin-1", "utf-8"),
            ("cp1252", "utf-8"),
            ("latin-1", "cp1256"),
        )
        for src, dst in transforms:
            try:
                converted = text.encode(src, errors="ignore").decode(dst, errors="ignore").strip()
            except Exception:
                converted = ""
            if converted and converted not in candidates:
                candidates.append(converted)

        def _quality(candidate):
            arabic_count = self._arabic_char_count(candidate)
            penalty = self._mojibake_penalty(candidate)
            return (arabic_count * 4) - penalty

        best = max(candidates, key=_quality)
        if _quality(best) > _quality(text):
            return best
        return text

    @api.model
    def _clean_text(self, value):
        return self._repair_arabic_mojibake(value)

    @api.model
    def _payload_sort_datetime(self, payload_row):
        value = payload_row.get("create_date") or payload_row.get("write_date")
        try:
            parsed = fields.Datetime.to_datetime(value)
            return parsed or datetime.min
        except Exception:
            return datetime.min

    @api.model
    def _build_sale_header_payload(
            self,
            invoice_id,
            status="pending",
            create_date=False,
            write_date=False,
            customer_name="",
            customer_phone="",
            total_amount=0.0,
            total_price=0.0,
            total_net_amount=0.0,
            promo_discount_amount=0.0,
            applied_program_name="",
            selected_program_name="",
            item_count=0,
            store_name="",
            note="",
            salesperson_name="",
            salesperson_code="",
            invoice_type="",
    ):
        return {
            "id": self._safe_int(invoice_id, 0),
            "invoice_number": self._safe_int(invoice_id, 0),
            "status": (str(status or "").strip().lower() or "pending"),
            "create_date": self._serialize_datetime(create_date),
            "write_date": self._serialize_datetime(write_date or create_date),
            "customer_name": self._clean_text(customer_name),
            "customer_phone": self._clean_text(customer_phone),
            "salesperson_name": salesperson_name,
            "salesperson_code": salesperson_code,
            "invoice_type": invoice_type,
            "total_amount": self._safe_float(total_amount, 0.0),
            "total_price": self._safe_float(total_price, 0.0),
            "total_net_amount": self._safe_float(total_net_amount, 0.0),
            "promo_discount_amount": self._safe_float(promo_discount_amount, 0.0),
            "applied_program_name": self._clean_text(applied_program_name),
            "selected_program_name": self._clean_text(selected_program_name),
            "item_count": self._safe_int(item_count, 0),
            "store_name": self._clean_text(store_name),
            "note": self._clean_text(note),
            "payment_method": "",
            "document_type": "sale",
        }

    @api.model
    def _build_sale_line_payload(
            self,
            line_id=0,
            product_name="",
            product_code="",
            qty=0.0,
            qty_str="",
            uom_name="",
            sell_price=0.0,
            net_amount=0.0,
    ):
        qty_value = self._safe_float(qty, 0.0)
        sell_price_value = self._safe_float(sell_price, 0.0)
        net_amount_value = self._safe_float(net_amount, 0.0)
        if not net_amount_value:
            net_amount_value = qty_value * sell_price_value
        return {
            "id": self._safe_int(line_id, 0),
            "product_name": self._clean_text(product_name),
            "product_code": self._clean_text(product_code),
            "qty": qty_value,
            "qty_str": str(qty_str or qty_value),
            "uom_name": self._clean_text(uom_name),
            "sell_price": sell_price_value,
            "net_amount": net_amount_value,
        }

    @api.model
    def _sale_customer_from_odoo_header(self, header):
        customer_name = (
                header.bill_customer_name
                or header.new_customer_name
                or (header.customer_id and header.customer_id.display_name)
                or ""
        )
        customer_phone = (
                header.bill_customer_phone
                or header.new_customer_phone
                or header.customer_mobile
                or header.customer_phone
                or ""
        )
        return (self._clean_text(customer_name), self._clean_text(customer_phone))

    @api.model
    def _pending_sale_header_payload_from_odoo(self, header):
        customer_name, customer_phone = self._sale_customer_from_odoo_header(header)
        total_price = self._safe_float(getattr(header, "total_price", 0.0), 0.0)
        total_net_amount = self._safe_float(getattr(header, "total_net_amount", 0.0) or total_price, 0.0)
        totals = header._posted_sale_totals()
        total_price = totals['total_bill']
        total_amount = total_net_amount = totals['total_bill_net']
        promo_discount_amount = self._safe_float(getattr(header, "promo_discount_amount", 0.0), 0.0)
        applied_program_name = ""
        selected_program_name = ""
        programs = getattr(header, "applied_program_ids", False)
        if programs:
            program = programs[:1]
            applied_program_name = (program.display_name or program.name or "").strip()
            selected_program_name = applied_program_name
        item_count = self._safe_int(header.number_of_products, 0) or len(header.line_ids)
        return self._build_sale_header_payload(
            invoice_id=header.id,
            status=(header.status or "pending"),
            create_date=header.create_date,
            write_date=header.write_date or header.create_date,
            customer_name=customer_name,
            customer_phone=customer_phone,
            salesperson_name=header.employee_id.display_name or "",
            salesperson_code=header.employee_id.accid or header.employee_id.barcode or "",
            invoice_type=self.env["ab_sales_ui_api"]._bill_wizard_invoice_type_label(header) or _("Sale"),
            total_amount=total_amount,
            total_price=total_price,
            total_net_amount=total_net_amount,
            promo_discount_amount=promo_discount_amount,
            applied_program_name=applied_program_name,
            selected_program_name=selected_program_name,
            item_count=item_count,
            store_name=header.store_id.display_name if header.store_id else "",
            note=header.description or "",
        )

    @api.model
    def _source_sale_header_for_return(self, return_header):
        return return_header._origin_sale() if return_header else self.env["ab_sales_header"]

    @api.model
    def _pending_return_header_payload_from_odoo(self, return_header):
        source_header = self._source_sale_header_for_return(return_header)
        return_label = _("Sales Return")
        customer_name = return_label
        customer_phone = ""
        if source_header:
            customer_name = (
                    source_header.bill_customer_name
                    or source_header.new_customer_name
                    or (source_header.customer_id and source_header.customer_id.display_name)
                    or customer_name
            )
            customer_phone = (
                    source_header.bill_customer_phone
                    or source_header.new_customer_phone
                    or source_header.customer_mobile
                    or source_header.customer_phone
                    or ""
            )
        total_amount = return_header._posted_sync_amount()
        invoice_number = return_header.origin_header_id
        return {
            "id": int(return_header.id),
            "origin_header_id": return_header.origin_header_id,
            "invoice_number": str(invoice_number),
            "invoice_type": return_label,
            "status": (return_header.status or "").strip().lower() or "pending",
            "create_date": self._serialize_datetime(return_header.create_date),
            "write_date": self._serialize_datetime(return_header.write_date or return_header.create_date),
            "customer_name": self._clean_text(customer_name) or return_label,
            "customer_phone": self._clean_text(customer_phone),
            "total_amount": total_amount,
            "item_count": len(return_header.line_ids),
            "store_name": self._clean_text(return_header.store_id.display_name if return_header.store_id else ""),
            "note": self._clean_text(return_header.notes or ""),
            "payment_method": "",
            "document_type": "return",
        }

    @api.model
    def _return_line_payload_from_odoo(self, line):
        qty = self._safe_float(line.qty, 0.0)
        sell_price = self._safe_float(line.sell_price, 0.0)
        net_amount = self._safe_float(line.line_value, 0.0)
        if not net_amount:
            net_amount = qty * sell_price
        product_name = line.product_id.display_name if line.product_id else ""
        product_code = ""
        if line.product_id:
            if "code" in line.product_id._fields:
                product_code = line.product_id.code or ""
            elif "default_code" in line.product_id._fields:
                product_code = line.product_id.default_code or ""
        if not product_name:
            product_name = product_code or str(line.id)
        return {
            "id": int(line.id),
            "product_name": self._clean_text(product_name),
            "product_code": self._clean_text(product_code),
            "qty": qty,
            "qty_str": line.qty_str or str(qty),
            "uom_name": self._clean_text(line.uom_id.display_name if line.uom_id else ""),
            "sell_price": sell_price,
            "net_amount": net_amount,
        }

    @api.model
    def _sale_line_payload_from_odoo(self, line):
        product_name = line.product_id.display_name if line.product_id else ""
        product_code = (line.product_code or "").strip()
        if not product_code and line.product_id:
            if "code" in line.product_id._fields:
                product_code = line.product_id.code or ""
            elif "default_code" in line.product_id._fields:
                product_code = line.product_id.default_code or ""
        if not product_name:
            product_name = product_code or str(line.id)
        qty = self._safe_float(line.qty, 0.0)
        sell_price = self._safe_float(line.sell_price, 0.0)
        net_amount = self._safe_float(line.net_amount, qty * sell_price)
        return self._build_sale_line_payload(
            line_id=line.id,
            product_name=product_name,
            product_code=product_code,
            qty=qty,
            qty_str=str(qty),
            uom_name=line.uom_id.display_name if line.uom_id else "",
            sell_price=sell_price,
            net_amount=net_amount,
        )

    @api.model
    def _pending_returns_source_odoo(self, store, limit):
        return_headers = self._fetch_pending_return_headers_from_odoo(store=store, limit=limit)
        return [self._pending_return_header_payload_from_odoo(header) for header in return_headers]

    @api.model
    def _sale_snapshot_source_odoo(self, store, invoice_id):
        header = self._get_cashier_sale_header_from_odoo(store=store, invoice_id=invoice_id, pending_only=False)
        if not header:
            return {}
        snapshot = self._pending_sale_header_payload_from_odoo(header)
        snapshot["is_delivery"] = header.is_delivery
        employee = header.employee_delivery_id
        snapshot["delivery_employee"] = {
            "id": employee.id, "display_name": employee.display_name,
        } if header.is_delivery and employee else False
        lines = [self._sale_line_payload_from_odoo(line) for line in header.line_ids.sorted("id")]
        snapshot["lines"] = lines
        snapshot["line_count"] = len(lines)
        return snapshot

    @api.model
    def cashier_set_delivery_employee(
        self, invoice_id, employee_id, expected_employee_id, store_id, session_token=False,
        expected_is_delivery=True,
    ):
        self._require_cashier_entry_access()
        if type(store_id) is not int or store_id <= 0:
            raise UserError(_("No sales store is available for cashier."))
        store = self._coerce_store(store_id=store_id, required=True)
        self._wallet_session(store, session_token, document_type="sale")
        if type(invoice_id) is not int or invoice_id <= 0:
            raise UserError(_("Invalid invoice id."))
        sale = self._get_cashier_sale_header_from_odoo(store, invoice_id, pending_only=True)
        if not sale:
            raise UserError(_("Delivery can only be updated on pending sales."))

        # Serialize with payment and recheck the assignment shown to the cashier.
        sale.lock_for_update(allow_referencing=True)
        sale.invalidate_recordset()
        if sale.store_id != store or not sale.sales_stock_sale or not sale._can_settle_sales_stock():
            raise UserError(_("Delivery can only be updated on pending sales."))
        if sale.is_delivery is not expected_is_delivery or sale.employee_delivery_id.id != expected_employee_id:
            raise UserError(_("Delivery details have changed. Refresh the bill and try again."))
        if type(employee_id) is not int or not self.env["ab_hr_employee"].search(
            fields.Domain("id", "=", employee_id)
            & fields.Domain("active", "=", True)
            & fields.Domain("is_working", "=", True),
            limit=1,
        ):
            raise UserError(_("Select a working delivery employee."))
        if not sale.is_delivery or employee_id != expected_employee_id:
            values = {"employee_delivery_id": employee_id}
            if not sale.is_delivery:
                values["is_delivery"] = True
            sale.with_context({}).sudo()._write_submission_state(values)
        return self._sale_snapshot_source_odoo(store, invoice_id)

    @api.model
    def get_cashier_bootstrap(self, session_token=False):
        self._require_cashier_access()
        return self._cashier_bootstrap_payload()

    @api.model
    def cashier_pin_login(
            self,
            employee_code="",
            pin="",
            device_uid="",
            device_name="",
            employee_id=False,
            employee_access_id=False,
    ):
        self._require_cashier_access()
        self._get_pos_hr_api()
        return {}

    @api.model
    def cashier_change_store(self, session_token, store_id):
        self._require_cashier_access()
        parsed_store_id = self._safe_int(store_id, 0)
        if not parsed_store_id:
            raise UserError(_("Store is required."))
        store = self._coerce_store(store_id=parsed_store_id, required=True, require_connection=False)
        payload = self._cashier_bootstrap_payload()
        payload.update({
            "default_store_id": store.id,
            "store_id": store.id,
            "store_name": store.display_name,
        })
        return payload

    @api.model
    def cashier_logout(self, session_token=False):
        self._require_cashier_access()
        return {"closed": True}

    @api.model
    def get_pending_invoices(self, limit=300, store_id=None, session_token=False):
        self._require_cashier_entry_access()
        limit = self._safe_int(limit, 300)
        limit = max(20, min(2000, limit))
        __, __, store = self._resolve_cashier_context(
            session_token=session_token,
            store_id=store_id,
            require_connection=False,
        )
        self._wallet_session(store, session_token, document_type="return")
        sale_payload = self._pending_sales_source_odoo(store=store, limit=limit)
        return_payload = self._pending_returns_source_odoo(store=store, limit=limit)
        payload = sale_payload + return_payload
        payload.sort(key=self._payload_sort_datetime, reverse=True)
        payload = payload[:limit]
        return {
            "invoices": payload,
            "total_pending": len(payload),
            "store_id": store.id,
            "store_name": store.display_name,
            "server_time": fields.Datetime.now(),
        }

    @api.model
    def get_invoice_snapshot(self, invoice_id, store_id=None, document_type="sale", session_token=False):
        self._require_cashier_entry_access()
        invoice_id = self._safe_int(invoice_id, 0)
        if not invoice_id:
            raise UserError(_("Invalid invoice id."))
        __, __, store = self._resolve_cashier_context(
            session_token=session_token,
            store_id=store_id,
            require_connection=False,
        )
        document_type = self._normalize_document_type(document_type)
        if document_type == "return":
            self._wallet_session(store, session_token, document_type="return")
            return_header = self._get_cashier_return_header(store=store, return_id=invoice_id, pending_only=False)
            if not return_header:
                raise UserError(_("Return document not found."))
            snapshot = self._pending_return_header_payload_from_odoo(return_header)
            lines = [self._return_line_payload_from_odoo(line) for line in return_header.line_ids.sorted("id")]
            snapshot["lines"] = lines
            snapshot["line_count"] = len(lines)
            return snapshot

        snapshot = self._sale_snapshot_source_odoo(store=store, invoice_id=invoice_id)
        if not snapshot:
            raise UserError(_("Invoice not found."))
        return snapshot

    @api.model
    def get_invoice_print_ref(self, invoice_id, store_id=None, document_type="sale", session_token=False):
        document = self._cashier_print_document(invoice_id, store_id, document_type, session_token)
        is_return = document._name == "ab_sales_return_header"
        return {
            "header_ref": -document.id if is_return else document.id,
            "document_type": "return" if is_return else "sale",
        }

    def _cashier_print_document(self, invoice_id, store_id, document_type, session_token):
        self._require_cashier_entry_access()
        invoice_id = self._safe_int(invoice_id, 0)
        if not invoice_id:
            raise UserError(_("Invalid invoice id."))
        document_type = self._normalize_document_type(document_type)
        __, __, store = self._resolve_cashier_context(
            session_token=session_token,
            store_id=store_id,
            require_connection=False,
        )
        self._wallet_session(store, session_token, document_type=document_type)
        if document_type == "return":
            return_header = self._get_cashier_return_header(store=store, return_id=invoice_id)
            if not return_header:
                raise UserError(_("Return document not found."))
            return return_header
        return self._get_cashier_sale_header_for_print(store=store, invoice_id=invoice_id)

    def _receipt_payments(self, document):
        refund = document._name == "ab_sales_return_header"
        kind = "refund" if refund else "payment"
        # Cashiers can see the tenders for this authorized bill without journal access.
        entry = self.env["ab_sales_cashier_header"].sudo().search(
            fields.Domain("store_id", "=", document.store_id.id)
            & fields.Domain("return_id" if refund else "sale_id", "=", document.id)
            & fields.Domain("entry_type", "=", kind)
            & fields.Domain("state", "=", "posted"),
            limit=1,
        )
        return ReceiptPayments(refund, tuple(
            (line.account_id.name, f"{abs(line.amount):.2f}")
            for line in entry.line_ids if line.line_type == kind
        ))

    @api.model
    def cashier_receipt(self, invoice_id, store_id, session_token, document_type="sale",
                        print_format="a4", printer_id=0, printer_name="", copies=1, preview=False):
        if type(copies) is not int or not 1 <= copies <= 10:
            raise UserError(_("Enter a whole number of copies from 1 to 10."))
        document = self._cashier_print_document(invoice_id, store_id, document_type, session_token)
        if not document:
            raise UserError(_("Invoice not found."))
        payments = self._receipt_payments(document)
        printer = self.env["ab_sales_ui_api"].with_context(ab_cashier_payments=payments)
        ref = -document.id if payments.refund else document.id
        if preview:
            return printer.bill_wizard_render_print_html(ref, print_format=print_format)
        for sent in range(copies):
            try:
                result = printer.bill_wizard_direct_print(
                    ref, print_format=print_format, printer_id=printer_id, printer_name=printer_name,
                )
            except UserError as exc:
                if not sent:
                    raise
                raise UserError(_(
                    "Sent %(sent)s of %(copies)s copies before printing stopped. Check the printer before retrying. %(error)s",
                    sent=sent, copies=copies, error=str(exc),
                )) from exc
        return result
