from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesPosApi(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    @api.model
    def pos_submit(self, payload=None, **kwargs):
        if payload is None and kwargs:
            payload = kwargs
        if isinstance(payload, dict):
            header_vals = payload.get("header") or {}
            if header_vals.get("is_doctor_prescription"):
                if not header_vals.get("doctor_id"):
                    raise UserError(_("Doctor is required for doctor prescription bills."))
                lines = payload.get("lines") or []
                if not any((line or {}).get("is_doctor_prescription_product") for line in lines):
                    raise UserError(_("At least one line must be marked as a prescription product."))
        return super().pos_submit(payload=payload)

