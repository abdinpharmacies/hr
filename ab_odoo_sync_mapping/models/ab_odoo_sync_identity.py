from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class AbOdooSyncIdentity(models.Model):
    _name = "ab_odoo_sync_identity"
    _description = "AB Odoo Sync Identity"
    _order = "target_model_name, target_res_id, db_serial, source_model_name"

    db_serial = fields.Integer(string="DB Serial", readonly=True, index=True)
    source_model_name = fields.Char(string="Source Model", readonly=True, index=True)
    source_rec_id = fields.Integer(string="Source Record ID", readonly=True, index=True)
    target_model_name = fields.Char(string="Target Model", readonly=True, index=True)
    target_res_id = fields.Integer(string="Target Record ID", readonly=True, index=True)
    state = fields.Selection(
        selection=[
            ("placeholder", "Placeholder"),
            ("resolved", "Resolved"),
            ("conflict", "Conflict"),
        ],
        default="resolved",

        readonly=True,
        index=True,
    )
    stable_key_json = fields.Json(string="Stable Keys", default=dict, readonly=True)
    last_upload_record_id = fields.Many2one(
        "ab_odoo_sync_upload_record",
        string="Last Upload Record",
        readonly=True,
        ondelete="set null",
    )
    note = fields.Text(string="Note", readonly=True)
    active = fields.Boolean(default=True, index=True)

    _uniq_source_identity = models.Constraint(
        "UNIQUE(db_serial, source_model_name, source_rec_id, target_model_name)",
        "Source identity must be unique per branch, source model, source ID, and target model.",
    )

    @api.model
    def _ensure_positive_int(self, value, field_name):
        try:
            parsed = int(value or 0)
        except (TypeError, ValueError) as ex:
            raise ValueError(_("%s must be a positive integer.") % field_name) from ex
        if parsed <= 0:
            raise ValueError(_("%s must be a positive integer.") % field_name)
        return parsed

    @api.model
    def _target_model(self, target_model_name):
        try:
            return self.env[target_model_name].with_context(
                active_test=False,
                skip_ab_odoo_sync_upload=True,
            ).sudo()
        except KeyError as ex:
            raise ValueError(_("Target model %(model)s does not exist.") % {"model": target_model_name}) from ex

    @api.model
    def _find_business_record(self, db_serial, source_model_name, source_rec_id, target_model_name):
        target_model = self._target_model(target_model_name)
        identity = self.sudo().with_context(active_test=False).search(
            [
                ("db_serial", "=", db_serial),
                ("source_model_name", "=", source_model_name),
                ("source_rec_id", "=", source_rec_id),
                ("target_model_name", "=", target_model_name),
            ],
            limit=1,
        )
        if identity and (identity.state == "conflict" or identity.target_res_id != source_rec_id):
            raise ValueError(_("Sync identity points to a different target record."))
        return target_model.browse(source_rec_id).exists()

    @api.model
    def mark_resolved(self, upload_record, target_model_name, target_res_id):
        target_res_id = self._ensure_positive_int(target_res_id, "target_res_id")
        payload = upload_record.payload_json or {}
        payload_fields = payload.get("fields") if isinstance(payload, dict) else {}
        payload_fields = payload_fields if isinstance(payload_fields, dict) else {}
        stable_keys = {
            key: payload_fields[key]
            for key in ("eplus_serial", "code", "barcode", "reference", "external_id", "name")
            if payload_fields.get(key) not in (None, False, "")
        }
        identity = self.sudo().search(
            [
                ("db_serial", "=", upload_record.db_serial),
                ("source_model_name", "=", upload_record.model_name),
                ("source_rec_id", "=", upload_record.rec_id),
                ("target_model_name", "=", target_model_name),
            ],
            limit=1,
        )
        vals = {
            "target_res_id": target_res_id,
            "state": "resolved",
            "stable_key_json": stable_keys,
            "last_upload_record_id": upload_record.id,
            "active": True,
            "note": False,
        }
        if identity:
            identity.write(vals)
            return identity
        vals.update(
            {
                "db_serial": upload_record.db_serial,
                "source_model_name": upload_record.model_name,
                "source_rec_id": upload_record.rec_id,
                "target_model_name": target_model_name,
            }
        )
        return self.sudo().create(vals)

    def unlink(self):
        raise UserError(_("Sync identities are audit records and cannot be deleted."))
