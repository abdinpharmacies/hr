from odoo import models, _
from odoo.exceptions import UserError


class AbSalesHeaderUnavailableReasonRequired(models.Model):
    _inherit = "ab_sales_header"

    def _unavailable_lines_missing_reason(self):
        self.ensure_one()
        unavailable_lines = self.line_ids.filtered(
            lambda l: (l.qty or 0.0) > 0.0 and (l.balance or 0.0) <= 0.0
        )
        return unavailable_lines.filtered(
            lambda l: (not l.unavailable_reason)
            or (l.unavailable_reason == "other" and not (l.unavailable_reason_other or "").strip())
        )

    def action_submit(self):
        for header in self:
            if not (header.pos_client_token or "").strip():
                raise UserError(_("Submit is only allowed for bills created from POS."))
            missing_lines = header._unavailable_lines_missing_reason()
            if missing_lines:
                labels = []
                for line in missing_lines:
                    product_name = line.product_id.display_name if line.product_id else _("Unknown product")
                    labels.append("- %s" % product_name)
                raise UserError(_(
                    "Products without available balance require a reason before submit.\n"
                    "If reason is 'Other', details are required.\n\n"
                    "Missing lines:\n%s"
                ) % "\n".join(labels))

        # Bypass the old wizard path and continue normal submit/push.
        return super(
            AbSalesHeaderUnavailableReasonRequired,
            self.with_context(allow_unavailable=True),
        ).action_submit()


class AbSalesPosApiUnavailableReasonRequired(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    def _pos_unavailable_action(self, header):
        # Disable the old wizard action for POS and rely on header validation.
        return None
