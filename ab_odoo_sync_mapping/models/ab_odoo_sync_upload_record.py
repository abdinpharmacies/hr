import logging
import json
import re
import uuid

from odoo import api, fields, models
from psycopg2 import OperationalError
from odoo.exceptions import UserError
from odoo.tools.translate import _

_logger = logging.getLogger(__name__)

_MODEL_NAME_RE = re.compile(r"^[a-z0-9_]+(?:\.[a-z0-9_]+)*$")
_SALES_PARENTS = {
    "ab_sales_line": "ab_sales_header",
    "ab_sales_return_line": "ab_sales_return_header",
}
_SALES_HEADERS = set(_SALES_PARENTS.values())
_SALES_REJECTION_STATUSES = {"rejected", "cancel", "cancelled", "canceled"}
_MAPPING_DONE = {"applied", "partially_applied"}
_PROMOTION_MODEL = "ab_promo_program"
_PROMOTION_FIELD = "applied_program_ids"


class MappingNotReady(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class AbOdooSyncUploadRecord(models.Model):
    _name = "ab_odoo_sync_upload_record"
    _description = "AB Odoo Sync Upload Record"
    _order = "received_at desc, id desc"

    db_serial = fields.Integer(string="DB Serial", index=True, readonly=True)
    event_uuid = fields.Char(string="Event UUID", index=True, readonly=True)
    model_name = fields.Char(string="Source Model", index=True, readonly=True)
    rec_id = fields.Integer(string="Source Record ID", index=True, readonly=True)
    source_revision = fields.Integer(string="Source Revision", index=True, readonly=True)
    source_operation = fields.Selection(
        string="Source Operation",
        selection=[("upsert", "Upsert"), ("archive", "Archive")],

        readonly=True,
        index=True,
    )
    source_write_date = fields.Datetime(string="Source Write Date", readonly=True, index=True)
    target_model_name = fields.Char(string="Target Model", index=True, readonly=True)
    apply_profile_id = fields.Many2one(
        "ab_odoo_sync_apply_profile",
        string="Apply Profile",
        readonly=True,
        index=True,
        ondelete="set null",
    )
    payload_json = fields.Json(string="Payload", default=dict, readonly=True)
    status = fields.Selection(
        string="Status",
        selection=[
            ("pending_mapping", "Pending Mapping"),
            ("pending", "Pending"),
            ("waiting_condition", "Waiting for Condition"),
            ("waiting_reference", "Waiting for Reference"),
            ("applied", "Applied"),
            ("partially_applied", "Partially Applied"),
            ("failed", "Failed"),
            ("raw_only", "Raw Only"),
            ("not_sync", "Not Sync"),
        ],
        default="pending",

        index=True,
        readonly=True,
    )
    skipped_fields_json = fields.Json(string="Skipped Fields", default=list, readonly=True)
    error_message = fields.Text(string="Error Message", readonly=True)
    received_at = fields.Datetime(string="Received At", default=fields.Datetime.now, readonly=True)
    applied_at = fields.Datetime(string="Applied At", readonly=True)
    attempt_count = fields.Integer(string="Attempt Count", default=0, readonly=True)
    override_mapping_ids = fields.One2many(
        "ab_odoo_sync_upload_field_override",
        "upload_record_id",
        string="Field Mapping Overrides",
    )
    active = fields.Boolean(default=True, index=True)

    _uniq_upload_record = models.Constraint(
        "UNIQUE(db_serial, model_name, rec_id)",
        "Uploaded record must be unique per database serial, source model, and source record ID.",
    )
    _uniq_upload_event_uuid = models.Constraint(
        "UNIQUE(event_uuid)",
        "Uploaded event UUID must be unique.",
    )

    @api.model
    def target_model_from_source(self, model_name):
        return (model_name or "").strip() or False

    @api.model
    def validate_source_model_name(self, model_name):
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError(_("model_name is required."))
        model_name = model_name.strip()
        if not _MODEL_NAME_RE.match(model_name):
            raise ValueError(
                _(
                    "model_name must contain lowercase letters, numbers, underscores, "
                    "and dots between model name segments only."
                )
            )
        return model_name

    @api.model
    def _normalize_payload_value(self, target_model, field_name, value):
        field = target_model._fields.get(field_name)
        if field and field.type == "many2one" and isinstance(value, (list, tuple)):
            return value[0] if value else False
        return value

    @api.model
    def upsert_from_upload(
        self,
        db_serial,
        model_name,
        rec_id,
        payload,
        event_uuid=None,
        source_revision=1,
        source_operation="upsert",
        source_write_date=None,
    ):
        model_name = self.validate_source_model_name(model_name)
        service = self.env["ab_odoo_sync_service"].sudo()
        security_error = service._upload_source_security_error(model_name)
        if security_error:
            raise ValueError(security_error)
        identifiers = {"db_serial": db_serial, "rec_id": rec_id, "source_revision": source_revision}
        for name, value in identifiers.items():
            if isinstance(value, (bool, float)):
                raise ValueError(_("Upload identifiers and revisions must be positive integers."))
            identifiers[name] = service.parse_positive_int(value, name)
            if identifiers[name] > 2147483647:
                raise ValueError(_("Upload identifiers and revisions exceed the supported integer range."))
        db_serial, rec_id, source_revision = (identifiers[name] for name in ("db_serial", "rec_id", "source_revision"))
        if not isinstance(payload, dict):
            raise ValueError(_("payload must be a JSON object."))
        try:
            json.dumps(payload, allow_nan=False)
        except (TypeError, ValueError) as ex:
            raise ValueError(_("payload must contain valid JSON values.")) from ex
        supplied_event = event_uuid is not None and event_uuid is not False
        event_uuid = str(event_uuid if supplied_event else uuid.uuid5(
            uuid.NAMESPACE_URL, f"ab-sync:{db_serial}:{model_name}:{rec_id}:{source_revision}"))
        try:
            event_uuid = str(uuid.UUID(event_uuid))
        except (TypeError, ValueError, AttributeError) as ex:
            raise ValueError(_("event_uuid must be a valid UUID.")) from ex
        if source_operation not in ("upsert", "archive"):
            raise ValueError(_("source_operation must be upsert or archive."))
        try:
            if source_write_date is not None and source_write_date is not False and not isinstance(source_write_date, str):
                raise ValueError()
            source_write_date = fields.Datetime.to_datetime(source_write_date) or False
        except (ValueError, TypeError, OverflowError) as ex:
            raise ValueError(_("source_write_date must be a valid datetime.")) from ex

        profile = self.env["ab_odoo_sync_apply_profile"].sudo().get_for_source(model_name)
        target_model_name = (
            profile.target_model_name
            if profile and profile.target_model_name
            else self.target_model_from_source(model_name)
        )
        status = "pending"
        if not profile:
            status = "pending_mapping"
        elif profile.apply_mode == "raw_only":
            status = "raw_only"
        elif profile.apply_mode == "ignore":
            status = "not_sync"
        vals = {
            "event_uuid": event_uuid,
            "payload_json": payload,
            "source_revision": source_revision,
            "source_operation": source_operation,
            "source_write_date": source_write_date or False,
            "target_model_name": target_model_name,
            "apply_profile_id": profile.id if profile else False,
            "status": status,
            "skipped_fields_json": [],
            "error_message": False if profile else _(
                "No active apply profile exists for source model %(model)s."
            ) % {"model": model_name},
            "received_at": fields.Datetime.now(),
            "applied_at": False,
            "active": True,
        }
        record = self.with_context(active_test=False).sudo().search(
            [
                ("db_serial", "=", db_serial),
                ("model_name", "=", model_name),
                ("rec_id", "=", rec_id),
            ],
            limit=1,
        )
        if record:
            if not record.try_lock_for_update(allow_referencing=True, limit=1):
                raise OperationalError("Concurrent upload update; retry delivery")
            record.invalidate_recordset()
        event_record = self.sudo().with_context(active_test=False).search([("event_uuid", "=", event_uuid)], limit=1)
        if event_record and (event_record != record or any((
            event_record.source_revision != source_revision,
            event_record.payload_json != payload,
            event_record.source_operation != source_operation,
            event_record.source_write_date != source_write_date,
        ))):
            raise ValueError(_("Event ID was reused with different content or identity."))
        if record:
            if source_revision == record.source_revision:
                if any((record.payload_json != payload,
                        record.source_operation != source_operation,
                        record.source_write_date != source_write_date,
                        supplied_event and record.event_uuid != event_uuid)):
                    raise ValueError(_("Source revision was reused with different content."))
                return record, False
            if source_revision < record.source_revision:
                return record, False
            vals["attempt_count"] = 0
            record.write(vals)
            return record, True

        vals.update(
            {
                "db_serial": db_serial,
                "model_name": model_name,
                "rec_id": rec_id,
            }
        )
        return self.sudo().create(vals), True

    @api.model
    def _sync_apply_user(self):
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        if admin and admin.active:
            return admin
        return self.env.user

    def action_reapply_with_current_mapping(self):
        self.check_access("write")
        records = self.sudo().exists()
        counts = {"applied": 0, "partially_applied": 0, "failed": 0, "waiting": 0, "skipped": 0}
        for record in records._in_apply_order():
            outcome = record._apply_to_target(manual=True)
            counts["waiting" if outcome in {"waiting_condition", "waiting_reference"} else outcome] += 1
        return self._notification(
            _("Odoo Sync Upload"),
            _("Reapplication finished: %(applied)s applied, %(partially_applied)s partially applied, "
              "%(waiting)s waiting, %(failed)s failed, %(skipped)s skipped (busy).") % counts,
            "success" if counts["applied"] == len(records) and records else "warning",
        )

    def action_reset_mapping_overrides(self):
        overrides = self.mapped("override_mapping_ids")
        count = len(overrides)
        overrides.unlink()
        return self._notification(
            _("Odoo Sync Upload"),
            _("Reset %(count)s field mapping override(s).") % {"count": count},
            "success" if count else "warning",
        )

    def action_mark_not_sync(self):
        records = self.filtered(
            lambda rec: rec.status
            in {
                "pending_mapping",
                "pending",
                "waiting_condition",
                "waiting_reference",
                "failed",
                "raw_only",
                "partially_applied",
            }
        )
        records.sudo().write(
            {
                "status": "not_sync",
                "applied_at": fields.Datetime.now(),
                "error_message": False,
            }
        )
        return self._notification(
            _("Odoo Sync Upload"),
            _("Marked %(count)s upload record(s) as Not Sync.") % {"count": len(records)},
            "success" if records else "warning",
        )

    def _notification(self, title, message, notification_type):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notification_type,
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def _get_target_model(self):
        self.ensure_one()
        try:
            return self.env[self.target_model_name].with_context(
                active_test=False,
                skip_ab_odoo_sync_upload=True,
                skip_receive_branch_filter=True,
                receive_sync=True,
            ).with_user(self._sync_apply_user()).sudo()
        except KeyError as ex:
            raise ValueError(_("Target sync model %(model)s does not exist.") % {"model": self.target_model_name}) from ex

    def _payload_fields(self):
        self.ensure_one()
        payload = self.payload_json or {}
        if not isinstance(payload, dict):
            raise ValueError(_("payload must be a JSON object."))
        nested_fields = payload.get("fields")
        if nested_fields is not None:
            if not isinstance(nested_fields, dict):
                raise ValueError(_("payload fields must be a JSON object."))
            return nested_fields
        return payload

    @api.model
    def _reference_id(self, reference):
        value = reference.get("id") if isinstance(reference, dict) else False
        if type(value) in (int, str):
            try:
                value = int(value)
            except ValueError:
                return False
            if 0 < value <= 2147483647:
                return value
        return False

    def _in_apply_order(self):
        return self.sorted(key=lambda upload: (upload.model_name in _SALES_PARENTS, upload.id))

    def _prefetch_apply_references(self):
        parent_ids = {}
        promo_ids = set()
        for upload in self:
            if upload.source_operation == "archive":
                continue
            payload = upload.payload_json or {}
            payload = payload.get("fields", payload)
            if not isinstance(payload, dict):
                continue  # Invalid payloads are reported by the individual apply.
            if upload.model_name in _SALES_PARENTS:
                parent_id = self._reference_id(payload.get("header_id"))
                if parent_id:
                    key = (upload.db_serial, _SALES_PARENTS[upload.model_name])
                    parent_ids.setdefault(key, set()).add(parent_id)
            if upload.model_name == "ab_sales_header" and isinstance(payload.get(_PROMOTION_FIELD), list):
                promo_ids.update(filter(None, map(self._reference_id, payload[_PROMOTION_FIELD])))

        parents = {}
        if parent_ids:
            domain = fields.Domain.OR(
                fields.Domain("db_serial", "=", serial)
                & fields.Domain("model_name", "=", model_name)
                & fields.Domain("rec_id", "in", list(ids))
                for (serial, model_name), ids in parent_ids.items()
            )
            for parent in self.search(domain):
                parents[parent.db_serial, parent.model_name, parent.rec_id] = parent
        promos = set()
        if promo_ids and _PROMOTION_MODEL in self.env:
            # Historical invoices can legitimately refer to archived promotions.
            promos = set(self.env[_PROMOTION_MODEL].sudo().browse(sorted(promo_ids)).exists().ids)
        return parents, promos

    def _check_sales_parent(self, payload, parents):
        parent_model = _SALES_PARENTS.get(self.model_name)
        if not parent_model:
            return
        parent_id = self._reference_id(payload.get("header_id"))
        parent = parents.get((self.db_serial, parent_model, parent_id))
        if (
            not parent or parent.status not in _MAPPING_DONE or parent.source_operation == "archive"
            or not parent.apply_profile_id.active
            or not parent.apply_profile_id._matches_map_when_domain(parent._payload_fields())
        ):
            raise MappingNotReady(
                "waiting_reference",
                _("Waiting for the mapped sales header from this branch (source ID: %(id)s).")
                % {"id": parent_id or "-"},
            )

    def _sales_scope_field(self):
        if self.model_name in _SALES_PARENTS:
            return "header_id"
        if self.model_name in _SALES_HEADERS:
            return "store_id"
        return False

    def _resolve_relation_reference(self, target_field, reference, mapping):
        self.ensure_one()
        if not reference:
            if mapping.required:
                raise ValueError(
                    _("Required relation %(field)s is empty.")
                    % {"field": mapping.source_field_name}
                )
            return False
        if not isinstance(reference, dict):
            raise ValueError(
                _("Relation payload for %(field)s must be an object.")
                % {"field": mapping.source_field_name}
            )

        relation_model = self.env[target_field.comodel_name].with_context(
            active_test=False,
            skip_ab_odoo_sync_upload=True,
            skip_receive_branch_filter=True,
            receive_sync=True,
        ).with_user(self._sync_apply_user()).sudo()
        if mapping.mapping_type in {"sync_many2one", "sync_many2many"}:
            source_rec_id = self._reference_id(reference)
            if not source_rec_id:
                raise ValueError(
                    _("Relation %(field)s is missing its source record ID.")
                    % {"field": mapping.source_field_name}
                )
            rules = self.env["ab_odoo_sync_rules"]
            source_model_name = reference.get("model") or relation_model._name
            allowed_source = (
                source_model_name == relation_model._name
                or (source_model_name == rules.user_source_model() and relation_model._name == rules.user_mirror_model())
            )
            if not allowed_source:
                raise ValueError(_("Relation %(field)s references an unexpected model.") % {"field": mapping.source_field_name})
            if {"db_serial", "rec_id"}.issubset(relation_model._fields):
                relation = relation_model.search(
                    [
                        ("db_serial", "=", self.db_serial),
                        ("rec_id", "=", source_rec_id),
                    ],
                    limit=1,
                )
                if relation and "payload_json" in relation._fields and (relation.payload_json or {}).get("placeholder") is True:
                    relation = relation_model.browse()
            else:
                relation = self.env["ab_odoo_sync_identity"].sudo()._find_business_record(
                    self.db_serial, source_model_name, source_rec_id, relation_model._name,
                )
        else:
            identity_values = reference.get("values") or {}
            source_key_value = identity_values.get(mapping.relation_source_key)
            if source_key_value in (None, False, ""):
                raise ValueError(
                    _("Relation %(field)s is missing stable key %(key)s.")
                    % {
                        "field": mapping.source_field_name,
                        "key": mapping.relation_source_key,
                    }
                )
            domain = fields.Domain(mapping.relation_target_key, "=", source_key_value)
            if {"db_serial", "rec_id"}.issubset(relation_model._fields):
                domain &= fields.Domain("db_serial", "=", self.db_serial)
            relation = relation_model.search(domain, limit=2)
            if len(relation) > 1:
                raise ValueError(
                    _(
                        "Stable relation %(field)s matched more than one report "
                        "record."
                    )
                    % {"field": mapping.source_field_name}
                )

        if not relation:
            raise MappingNotReady(
                "waiting_reference",
                _("Waiting for %(model)s reference %(id)s for field %(field)s.")
                % {"model": relation_model._name, "id": self._reference_id(reference) or "-", "field": mapping.source_field_name},
            )
        return relation.id

    def _resolve_sales_promotions(self, references, known_ids):
        requested = set()
        for ref in references:
            promo_id = self._reference_id(ref)
            if not promo_id or ref.get("model", _PROMOTION_MODEL) != _PROMOTION_MODEL:
                raise ValueError(_("Applied promotions must reference valid promotion IDs."))
            requested.add(promo_id)
        return sorted(requested & known_ids), sorted(requested - known_ids)

    def _prepare_target_vals(self, target_model, payload_fields, promos, rejected_update=False):
        self.ensure_one()
        profile = self.apply_profile_id
        if not profile or not profile.active:
            raise ValueError(
                _("No active apply profile exists for source model %(model)s.")
                % {"model": self.model_name}
            )
        if profile.apply_mode == "raw_only":
            return {}, [], False
        if profile.apply_mode == "ignore":
            return {}, [], False
        if profile.target_model_name != self.target_model_name:
            raise ValueError(_("Upload target does not match its active apply profile."))
        if profile.apply_mode == "mirror_sync" and (
            "db_serial" not in target_model._fields or "rec_id" not in target_model._fields
        ):
            raise ValueError(
                _("Target sync model %(model)s must define db_serial and rec_id fields.")
                % {"model": self.target_model_name}
            )

        vals = {}
        if profile.apply_mode == "mirror_sync":
            vals.update(
                {
                    "db_serial": self.db_serial,
                    "rec_id": self.rec_id,
                }
            )
        meta_vals = {
            "payload_json": self.payload_json or {},
            "source_revision": self.source_revision,
            "event_uuid": self.event_uuid,
            "source_operation": self.source_operation,
            "source_write_date": self.source_write_date,
            "synced_at": fields.Datetime.now(),
        }
        for field_name, value in meta_vals.items():
            if profile.apply_mode == "mirror_sync" and field_name in target_model._fields:
                vals[field_name] = value

        effective_mappings = self._effective_mappings()
        enabled_mappings = [mapping for mapping in effective_mappings if mapping.sync_enabled]
        ignored_source_fields = {
            mapping.source_field_name for mapping in effective_mappings
            if not mapping.sync_enabled or mapping.mapping_type == "ignore"
        }

        if self.source_operation == "archive":
            if "active" not in target_model._fields:
                raise ValueError(
                    _("Target sync model %(model)s cannot archive records because it has no active field.")
                    % {"model": self.target_model_name}
                )
            vals["active"] = False
            return vals, sorted(set(payload_fields) - {"id", "active"} - ignored_source_fields), False
        if rejected_update:
            vals["status"] = payload_fields["status"]
            return vals, [], False
        active_mappings = [
            mapping for mapping in enabled_mappings if mapping.mapping_type != "ignore"
        ]

        handled_source_fields = set(ignored_source_fields)
        waiting_promotion = False
        scope_field = self._sales_scope_field() if profile.apply_mode == "mirror_sync" else False
        for mapping in active_mappings:
            if mapping.source_field_name not in payload_fields:
                if mapping.required:
                    raise ValueError(
                        _("Required source field %(field)s is missing from the payload.")
                        % {"field": mapping.source_field_name}
                    )
                continue

            value = payload_fields[mapping.source_field_name]
            target_field = target_model._fields[mapping.target_field_name]
            if not self.env["ab_odoo_sync_apply_profile"]._is_writable_sync_target_field(target_field):
                continue
            if target_field.name == scope_field and (
                mapping.source_field_name != scope_field or mapping.mapping_type != "sync_many2one"
            ):
                raise MappingNotReady(
                    "waiting_reference",
                    _("Waiting for a mapped value for scope field %(field)s.") % {"field": scope_field},
                )
            if mapping.mapping_type == "direct":
                if target_field.type in {"many2one", "one2many", "many2many"}:
                    raise ValueError(
                        _("Relational target field %(field)s requires a relation mapping type.")
                        % {"field": mapping.target_field_name}
                    )
                vals[mapping.target_field_name] = value
            elif mapping.mapping_type in {"sync_many2one", "stable_many2one"}:
                vals[mapping.target_field_name] = self._resolve_relation_reference(
                    target_field,
                    value,
                    mapping,
                )
            elif mapping.mapping_type in {"sync_many2many", "stable_many2many"}:
                if not isinstance(value, list):
                    raise ValueError(
                        _("Relation payload for %(field)s must be a list.")
                        % {"field": mapping.source_field_name}
                    )
                if (
                    self.model_name == "ab_sales_header"
                    and mapping.source_field_name == mapping.target_field_name == _PROMOTION_FIELD
                    and target_field.comodel_name == _PROMOTION_MODEL
                    and mapping.mapping_type == "sync_many2many"
                ):
                    relation_ids, missing = self._resolve_sales_promotions(value, promos)
                    if missing:
                        waiting_promotion = _("Waiting for promotion IDs: %(ids)s.") % {
                            "ids": ", ".join(map(str, missing)),
                        }
                        if mapping.required:
                            raise MappingNotReady("waiting_reference", waiting_promotion)
                else:
                    relation_ids = [
                        self._resolve_relation_reference(target_field, reference, mapping)
                        for reference in value
                    ]
                vals[mapping.target_field_name] = [fields.Command.set(relation_ids)]
            else:
                continue
            handled_source_fields.add(mapping.source_field_name)

        skipped_fields = set(payload_fields) - handled_source_fields - {"id"}
        if waiting_promotion:
            skipped_fields.add(_PROMOTION_FIELD)
        return vals, sorted(skipped_fields), waiting_promotion

    def _effective_mappings(self):
        self.ensure_one()
        mappings_by_source = {}
        for mapping in self.apply_profile_id.mapping_ids.sorted("sequence"):
            mappings_by_source.setdefault(mapping.source_field_name, []).append(mapping)
        for override in self.override_mapping_ids.sorted("sequence"):
            mappings_by_source[override.source_field_name] = [override]
        return sorted(
            [mapping for mappings in mappings_by_source.values() for mapping in mappings],
            key=lambda mapping: (mapping.sequence, mapping.source_field_name, mapping.id),
        )

    def _apply_to_mirror_model(self, target_model, vals, rejected_update=False):
        self.ensure_one()
        existing = target_model.search(
            [
                ("db_serial", "=", self.db_serial),
                ("rec_id", "=", self.rec_id),
            ],
            limit=1,
        )
        if rejected_update and (not existing or (existing.payload_json or {}).get("placeholder") is True):
            raise MappingNotReady("waiting_condition", _("The incoming record does not match the Map When domain."))
        if existing:
            existing.write(vals)
            return existing
        if self.source_operation == "archive":
            return existing
        try:
            with self.env.cr.savepoint(flush=False):
                return target_model.create(vals)
        except Exception:
            existing = target_model.search(
                [
                    ("db_serial", "=", self.db_serial),
                    ("rec_id", "=", self.rec_id),
                ],
                limit=1,
            )
            if existing:
                existing.write(vals)
                return existing
            raise

    def _apply_to_business_model(self, target_model, vals):
        self.ensure_one()
        identity_model = self.env["ab_odoo_sync_identity"].sudo()
        target_res_id = self.rec_id
        existing = identity_model._find_business_record(
            self.db_serial, self.model_name, target_res_id, target_model._name,
        )
        if not existing:
            if self.source_operation == "archive":
                return existing
            raise MappingNotReady(
                "waiting_reference",
                _("Waiting for an existing %(model)s record (source ID: %(id)s).")
                % {"model": target_model._name, "id": target_res_id},
            )
        existing.write(vals)
        identity_model.mark_resolved(self, target_model._name, target_res_id)
        return existing

    def _apply_to_target(self, manual=False, references=None):
        self.ensure_one()
        if manual:
            # Intake already holds the row lock from upsert; manual calls must acquire it.
            locked = self.try_lock_for_update(allow_referencing=True, limit=1)
            if not locked:
                return "skipped"
            self = locked
            self.invalidate_recordset()
        sync_user = self._sync_apply_user()
        if sync_user and self.env.uid != sync_user.id:
            self = self.with_user(sync_user).sudo()

        try:
            with self.env.cr.savepoint():
                profile = self.apply_profile_id
                if manual:
                    profile = self.env["ab_odoo_sync_apply_profile"].sudo().get_for_source(self.model_name)
                    if not profile:
                        raise UserError(_("No active apply profile exists for this upload."))
                    if profile.apply_mode not in {"mirror_sync", "business_model"}:
                        raise UserError(
                            _("Change apply profile %(profile)s to Mirror Sync Model or Business Model before reapplying.")
                            % {"profile": profile.display_name}
                        )
                    self.write({
                        "apply_profile_id": profile.id,
                        "target_model_name": profile.target_model_name,
                    })
                payload = self._payload_fields()
                rejected_update = False
                if self.source_operation != "archive" and not profile._matches_map_when_domain(payload):
                    rejected_update = (
                        self.model_name in _SALES_HEADERS
                        and profile.apply_mode == "mirror_sync"
                        and isinstance(payload.get("status"), str)
                        and payload["status"] in _SALES_REJECTION_STATUSES
                    )
                    if not rejected_update:
                        raise MappingNotReady("waiting_condition", _("The incoming record does not match the Map When domain."))
                parents, promos = references if references is not None else self._prefetch_apply_references()
                if self.source_operation != "archive":
                    self._check_sales_parent(payload, parents)

                target_model = self._get_target_model()
                vals, skipped_fields, warning = self._prepare_target_vals(target_model, payload, promos, rejected_update)
                if self.source_operation != "archive" and not rejected_update:
                    scope_field = self._sales_scope_field()
                    if profile.apply_mode == "mirror_sync" and scope_field and not vals.get(scope_field):
                        raise MappingNotReady(
                            "waiting_reference",
                            _("Waiting for a mapped value for scope field %(field)s.") % {"field": scope_field},
                        )
                if profile.apply_mode == "business_model":
                    self._apply_to_business_model(target_model, vals)
                else:
                    self._apply_to_mirror_model(target_model, vals, rejected_update)
                status = "partially_applied" if skipped_fields else "applied"
                self.write({
                    "status": status,
                    "attempt_count": self.attempt_count + 1,
                    "skipped_fields_json": skipped_fields,
                    "error_message": warning,
                    "applied_at": fields.Datetime.now(),
                })
        except MappingNotReady as ex:
            self.write({
                "apply_profile_id": profile.id,
                "target_model_name": profile.target_model_name,
                "status": ex.status,
                "error_message": str(ex),
            })
            return ex.status
        except Exception as ex:
            _logger.exception(
                "ab_odoo_sync upload apply failed for %s db_serial=%s rec_id=%s",
                self.model_name,
                self.db_serial,
                self.rec_id,
            )
            self.write(
                {
                    "status": "failed",
                    "attempt_count": self.attempt_count + 1,
                    "error_message": str(ex),
                    "applied_at": fields.Datetime.now(),
                }
            )
            return "failed"

        return status

    def unlink(self):
        raise UserError(_("Sync upload records are audit records and cannot be deleted."))
