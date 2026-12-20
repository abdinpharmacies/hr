from odoo import api, models, _
from odoo.exceptions import UserError


class AbSalesPosApi(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    @api.model
    def _pos_allowed_header_fields(self):
        return super()._pos_allowed_header_fields() | {"sales_channel_id"}

    @api.model
    def _pos_create_prepending_header_from_payload(self, payload):
        incoming = payload.get("header") or {}
        token = str(incoming.get("pos_client_token") or "").strip()
        existing = token and self.env["ab_sales_header"].with_context(active_test=False).search(
            [("pos_client_token", "=", token)], limit=1
        )
        if not existing:
            channel_id = self._pos_editable_header_vals(incoming).get("sales_channel_id")
            try:
                channel_id = int(channel_id or 0)
            except (TypeError, ValueError):
                channel_id = 0
            channel = self.env["ab_sales_channel"].browse(channel_id).exists()
            if not channel or not channel.active:
                raise UserError(_("Select an active Sales Channel before submitting the sale."))
            channel.check_access("read")
        return super()._pos_create_prepending_header_from_payload(payload)
