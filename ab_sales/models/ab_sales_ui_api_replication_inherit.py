# -*- coding: utf-8 -*-

from odoo import _, api, models
from odoo.exceptions import UserError


class AbSalesUiApiReplicationInherit(models.TransientModel):
    _inherit = "ab_sales_ui_api"
    _POS_REPLICATION_CRON_PREFIX = "Replicate"

    @api.model
    def pos_replication_active_crons(self):
        Cron = self.env["ir.cron"].sudo()
        rows = Cron.search_read(
            [
                ("active", "=", True),
                ("model_id.model", "=", "ab_odoo_replication"),
                ("name", "like", f"{self._POS_REPLICATION_CRON_PREFIX}%"),
            ],
            ["name", "nextcall", "lastcall", "user_id", "model_id", "state"],
            order="name asc",
        )
        out = []
        for row in rows:
            name = row.get("name") or ""
            if not name.startswith(self._POS_REPLICATION_CRON_PREFIX):
                continue
            out.append(
                {
                    "id": int(row.get("id") or 0),
                    "name": name,
                    "nextcall": row.get("nextcall"),
                    "lastcall": row.get("lastcall"),
                    "user_name": (row.get("user_id") or [False, ""])[1] or "",
                    "model_name": (row.get("model_id") or [False, ""])[1] or "",
                    "state": row.get("state") or "",
                }
            )
        return out

    @api.model
    def pos_replication_run_cron(self, cron_id):
        cron_id = int(cron_id or 0)
        if not cron_id:
            raise UserError(_("Missing cron id."))

        cron = self.env["ir.cron"].sudo().browse(cron_id).exists()
        if not cron:
            raise UserError(_("Cron not found."))
        if not cron.active:
            raise UserError(_("Selected cron is inactive."))
        if cron.model_id.model != "ab_odoo_replication":
            raise UserError(_("Only ab_odoo_replication cron is allowed."))
        if not (cron.name or "").startswith(self._POS_REPLICATION_CRON_PREFIX):
            raise UserError(_("Cron name must start with '%s'.") % self._POS_REPLICATION_CRON_PREFIX)

        if hasattr(cron, "method_direct_trigger"):
            cron.method_direct_trigger()
        elif cron.ir_actions_server_id:
            cron.ir_actions_server_id.sudo().run()
        else:
            raise UserError(_("Selected cron cannot be triggered manually."))

        return {
            "id": cron.id,
            "name": cron.name or "",
            "message": _("Cron has been triggered."),
        }
