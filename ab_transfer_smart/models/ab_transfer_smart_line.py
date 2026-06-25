# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


SMART_LINE_LOCKED_STAGES = ("pre_submit", "submit")


class AbTransferSmartLine(models.Model):
    _name = "ab_transfer_smart_line"
    _inherit = "ab_transfer_line"
    _description = "Smart Transfer Line"
    _order = "id desc"

    smart_stage = fields.Selection(
        related="header_id.smart_stage",
        string="Smart Stage",
        readonly=True,
    )

    exclusion_reason = fields.Selection(
        selection=[
            ("expired", "Expired"),
            ("damaged", "Damaged"),
            ("wrong_balance", "Wrong Balance"),
            ("dropout_coverage", "Dropout Coverage"),
        ],
        string="Exclusion Reason",
        copy=False,
    )

    def _check_smart_line_editable(self):
        locked = self.filtered(
            lambda rec: rec.header_id.is_submitted
            or rec.header_id.smart_stage in SMART_LINE_LOCKED_STAGES
        )
        if locked:
            raise ValidationError(_("Pre-submitted smart transfer lines cannot be edited."))

    @api.model_create_multi
    def create(self, vals_list):
        header_ids = [vals.get("header_id") for vals in vals_list if vals.get("header_id")]
        if header_ids:
            headers = self.env["ab_transfer_header"].browse(header_ids).exists()
            locked = headers.filtered(
                lambda rec: rec.is_submitted or rec.smart_stage in SMART_LINE_LOCKED_STAGES
            )
            if locked:
                raise ValidationError(_("Pre-submitted smart transfer lines cannot be edited."))
        return super().create(vals_list)

    def write(self, vals):
        allowed_system_fields = {"state", "is_submitted"}
        if vals and set(vals) - allowed_system_fields:
            self._check_smart_line_editable()
        return super().write(vals)

    def unlink(self):
        self._check_smart_line_editable()
        return super().unlink()
