import logging

from odoo import api, models
from odoo.tools.translate import _

from .ab_odoo_sync_security import (
    SyncConfigurationError,
    normalize_hdd_serial,
    validate_sync_key_value,
)


_logger = logging.getLogger(__name__)
_APPLY_CAPABLE_MODES = {"mirror_sync", "business_model"}
_PROTECTED_UPLOAD_MODEL_PREFIXES = ("ab_odoo_sync", "ab.odoo.sync.")


class SyncAuthorizationError(Exception):
    pass


class SyncHardwarePendingError(Exception):
    pass


class SyncHardwareMismatchError(Exception):
    pass


class AbOdooSyncMappingService(models.AbstractModel):
    _inherit = "ab_odoo_sync_service"

    @api.model
    def get_registered_branch(self, db_serial):
        db_serial = self.parse_positive_int(db_serial, "db_serial")
        branch = self.env["ab_odoo_sync_branch_registry"].sudo().search(
            [("db_serial", "=", db_serial), ("active", "=", True)],
            limit=1,
        )
        if not branch:
            raise ValueError(_("Unknown or inactive db_serial."))
        return branch

    @api.model
    def get_registered_branch_for_auth(self, db_serial):
        db_serial = self.parse_positive_int(db_serial, "db_serial")
        branches = self.env["ab_odoo_sync_branch_registry"].sudo().search(
            [("db_serial", "=", db_serial), ("active", "=", True)]
        )
        if len(branches) != 1:
            raise SyncAuthorizationError()
        return branches

    @api.private
    def authenticate_branch_request(self, payload, received_key):
        if not isinstance(payload, dict):
            raise SyncAuthorizationError()
        try:
            branch = self.get_registered_branch_for_auth(payload.get("db_serial"))
        except ValueError as ex:
            raise SyncAuthorizationError() from ex

        if not validate_sync_key_value(received_key):
            raise SyncAuthorizationError()
        try:
            key_ok = branch.verify_api_key(received_key)
        except SyncConfigurationError as ex:
            _logger.exception("AB Odoo Sync branch authentication is not configured")
            raise SyncAuthorizationError() from ex
        if not key_ok:
            raise SyncAuthorizationError()

        hdd_serial = normalize_hdd_serial(payload.get("hdd_serial"))
        accepted, hardware_error = branch.enroll_pending_hardware(hdd_serial)
        if accepted:
            return branch
        if hardware_error == "hardware_pending":
            raise SyncHardwarePendingError()
        raise SyncHardwareMismatchError()

    @api.private
    def receive_upload_batch(self, payload, branch):
        """The controller supplies the authenticated identity, never a row claim."""
        branch.ensure_one()
        if branch._name != "ab_odoo_sync_branch_registry" or not branch.active:
            raise SyncAuthorizationError()
        if not isinstance(payload, dict) or self.parse_positive_int(payload.get("db_serial"), "db_serial") != branch.db_serial:
            raise SyncAuthorizationError()
        records = payload.get("records")
        if not isinstance(records, list):
            raise ValueError(_("records must be a JSON array."))
        Uploads = self.env["ab_odoo_sync_upload_record"].sudo()
        # Keep the legacy counter for upload clients; mapping no longer schedules jobs.
        result = {"accepted": 0, "queued": 0, "ignored": 0, "failed": 0, "errors": []}
        for index, row in enumerate(records):
            try:
                with self.env.cr.savepoint():
                    if not isinstance(row, dict):
                        raise ValueError(_("Each upload row must be a JSON object."))
                    if "db_serial" in row and (
                        isinstance(row["db_serial"], (bool, float))
                        or self.parse_positive_int(row["db_serial"], "db_serial") != branch.db_serial
                    ):
                        raise ValueError(_("Row branch identity does not match the authenticated branch."))
                    upload, changed = Uploads.upsert_from_upload(
                        db_serial=branch.db_serial,
                        model_name=row.get("model_name"),
                        rec_id=row.get("rec_id"),
                        payload=row.get("payload"),
                        event_uuid=row.get("event_uuid"),
                        source_revision=row.get("source_revision", 1),
                        source_operation=row.get("operation", "upsert"),
                        source_write_date=row.get("source_write_date"),
                    )
            except ValueError as ex:
                result["failed"] += 1
                result["errors"].append({"index": index, "error": str(ex)})
                continue
            result["accepted"] += 1
            if not changed:
                result["ignored"] += 1
                continue
            profile = upload.apply_profile_id
            if profile.active and profile.auto_apply and profile.apply_mode in _APPLY_CAPABLE_MODES:
                # Applying uses a separate savepoint so a mapping error cannot undo storage.
                upload._apply_to_target()
        branch._touch_last_upload()
        return result

    @api.model
    def _upload_source_security_error(self, model_name):
        rules = self.env["ab_odoo_sync_rules"].sudo()
        if rules.is_upload_source_forbidden(model_name):
            return _(
                "Source model %(model)s is protected by sync-rules.md and cannot be uploaded from branches."
            ) % {"model": model_name}
        if model_name and model_name.startswith(_PROTECTED_UPLOAD_MODEL_PREFIXES):
            return _(
                "Source model %(model)s is an internal sync security model and cannot be uploaded from branches."
            ) % {"model": model_name}
        return False

    @api.model
    def _force_next_id(self, model, target_id):
        self.env.cr.execute(
            "SELECT pg_get_serial_sequence(%s, 'id')", (model._table,)
        )
        row = self.env.cr.fetchone()
        sequence_name = row and row[0]
        if not sequence_name:
            raise ValueError(
                _("No sequence found for model %(model)s.")
                % {"model": model._name}
            )
        self.env.cr.execute(
            "SELECT setval(%s::regclass, %s, false)",
            (sequence_name, int(target_id)),
        )
