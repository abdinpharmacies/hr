from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesPosApi(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    @api.model
    def _default_doctor_prescription_line_flags(self, payload):
        header_vals = payload.get("header") or {}
        try:
            doctor_id = int(header_vals.get("doctor_id") or 0)
        except Exception:
            doctor_id = 0
        if not doctor_id:
            return

        lines = payload.get("lines") or []
        missing_flag_product_ids = []
        for line in lines:
            if not isinstance(line, dict) or "is_doctor_prescription_product" in line:
                continue
            try:
                product_id = int(line.get("product_id") or 0)
            except Exception:
                product_id = 0
            if product_id:
                missing_flag_product_ids.append(product_id)
        if not missing_flag_product_ids:
            return

        prescription_products = self.env["ab_product_doctor_prescription"].sudo().search([
            ("doctor_id", "=", doctor_id),
            ("product_id", "in", list(set(missing_flag_product_ids))),
            ("active", "=", True),
        ])
        prescription_product_ids = set(prescription_products.mapped("product_id").ids)
        for line in lines:
            if not isinstance(line, dict) or "is_doctor_prescription_product" in line:
                continue
            try:
                product_id = int(line.get("product_id") or 0)
            except Exception:
                product_id = 0
            line["is_doctor_prescription_product"] = product_id in prescription_product_ids

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        if payload is None and kwargs:
            payload = kwargs
        if isinstance(payload, dict):
            header_vals = payload.get("header") or {}
            if header_vals.get("is_doctor_prescription"):
                if not header_vals.get("doctor_id"):
                    raise UserError(_("Doctor is required for doctor prescription bills."))
                self._default_doctor_prescription_line_flags(payload)
                lines = payload.get("lines") or []
                if not any((line or {}).get("is_doctor_prescription_product") for line in lines):
                    raise UserError(_("At least one line must be marked as a prescription product."))
        return super().pos_submit(payload=payload)
