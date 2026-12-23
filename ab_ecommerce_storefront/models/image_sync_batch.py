import base64
import hashlib
import logging
import os
import re
import tempfile
from collections import Counter
from datetime import timezone

import psutil
from psycopg2.errors import DeadlockDetected, SerializationFailure

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.integration_queue_job.exception import RetryableJobError


_logger = logging.getLogger(__name__)
_INTERNAL = object()
BUSY_PHASES = ("scanning", "applying")
SUCCESS_STATES = ("updated", "unchanged")
REVIEW_STATES = ("needs_match", "choose", "connection_error", "invalid", "changed", "error")
FILE_STATES = [
    ("uploaded", "Uploaded — not applied"),
    ("pending_scan", "Waiting for scan"),
    ("ready", "Ready to apply"),
    ("needs_match", "Confirm product"),
    ("choose", "Choose an image"),
    ("connection_error", "Connection unavailable"),
    ("invalid", "Invalid image"),
    ("changed", "Current image changed"),
    ("queued", "Waiting to apply"),
    ("updated", "Applied"),
    ("unchanged", "Already applied"),
    ("ignored", "Not chosen"),
    ("error", "Application failed"),
]
ISSUES = [
    ("uploaded", "Files received. Scan and review before applying."),
    ("ready", "Image matched. Review the current and proposed images before applying."),
    ("copy_name", "The filename contains Copy. Confirm the suggested product code."),
    ("no_match", "No product matched. Enter a product code and confirm it."),
    ("conflict", "More than one image or product matched. Choose the intended image and product."),
    ("connection", "E-Plus is unavailable. The current product image has been kept. Retry later."),
    ("invalid", "This file could not be validated as a supported image."),
    ("changed", "The product image changed after review. Scan again before replacing it."),
    ("updated", "The image was applied."),
    ("unchanged", "This image is already applied."),
    ("ignored", "Another image was chosen for this product."),
    ("error", "The image could not be applied. The previous image and publication state were kept."),
    ("scope", "The matched product belongs to another company or website."),
]
EVENTS = [
    ("upload_started", "Upload started"), ("upload_completed", "Files received"),
    ("scanning", "Scan started"), ("scan_progress", "Scan progress saved"), ("scan_completed", "Scan completed"),
    ("applying", "Application started"), ("apply_progress", "Application progress saved"),
    ("apply_completed", "Application completed"), ("pause_requested", "Pause requested"),
    ("paused", "Processing paused"),
    ("task_cancelled", "Stopped task cancelled"),
]


def _internal(records):
    return records.with_context(ab_image_sync_internal=_INTERNAL)


def _job_worker_is_alive(job):
    if job.worker_pid <= 0 or not job.date_started:
        return True
    try:
        process = psutil.Process(job.worker_pid)
        started_at = job.date_started.replace(tzinfo=timezone.utc).timestamp()
        return (
            process.is_running()
            and process.status() != psutil.STATUS_ZOMBIE
            and process.create_time() <= started_at + 2
        )
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


class StorefrontImageBatch(models.Model):
    _name = "ab_storefront_image_batch"
    _description = "Product Image Batch"
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    website_id = fields.Many2one("website", required=True, readonly=True, check_company=True)
    phase = fields.Selection([
        ("uploading", "Receiving files"),
        ("review", "Review"),
        ("scanning", "Scanning"),
        ("applying", "Applying"),
        ("paused", "Paused"),
        ("done", "Completed"),
    ], default="uploading", required=True, readonly=True)
    state = fields.Selection([
        ("uploading", "Upload incomplete"),
        ("review", "Review"),
        ("scanning", "Scanning"),
        ("applying", "Applying"),
        ("paused", "Paused"),
        ("interrupted", "Interrupted — resume required"),
        ("partial", "Completed with items to review"),
        ("done", "Completed"),
    ], compute="_compute_summary")
    line_ids = fields.One2many("ab_storefront_image_file", "batch_id")
    file_count = fields.Integer(compute="_compute_summary", string="Received Files")
    applied_count = fields.Integer(compute="_compute_summary", string="Applied")
    unchanged_count = fields.Integer(compute="_compute_summary", string="Already Applied")
    review_count = fields.Integer(compute="_compute_summary", string="Need Review")
    ready_count = fields.Integer(compute="_compute_summary", string="Ready to Apply")
    ignored_count = fields.Integer(compute="_compute_summary", string="Not Chosen")
    progress = fields.Float(compute="_compute_summary", string="Processing Progress")
    summary = fields.Char(compute="_compute_summary")
    interruption_message = fields.Char(compute="_compute_summary")
    generation = fields.Integer(default=0, readonly=True)
    pause_requested = fields.Boolean(compute="_compute_pause_requested")
    job_uuid = fields.Char(readonly=True, copy=False, groups="base.group_system")
    job_state = fields.Char(compute="_compute_job_state")
    resume_phase = fields.Selection([("scanning", "Scanning"), ("applying", "Applying")], readonly=True)
    event_ids = fields.One2many("ab_storefront_image_event", "batch_id", readonly=True)

    @api.depends("event_ids.kind", "event_ids.generation", "generation", "phase")
    def _compute_pause_requested(self):
        for batch in self:
            batch.pause_requested = batch.phase in BUSY_PHASES and any(
                event.kind == "pause_requested" and event.generation == batch.generation
                for event in batch.event_ids
            )

    @api.depends("job_uuid", "phase")
    @api.depends_context("uid", "company")
    def _compute_job_state(self):
        jobs = self.env["queue.job"]
        self.check_access("read")
        if (self.env.user.has_group("base.group_system")
                or self.env.user.has_group("ab_ecommerce_storefront.group_staff_images")):
            allowed = self.filtered(lambda batch: batch.company_id in self.env.companies
                                    and batch.website_id.company_id == batch.company_id)
            references = {batch.id: batch.sudo().job_uuid for batch in allowed}
            jobs_sudo = jobs.sudo().search(
                fields.Domain("uuid", "in", [uuid for uuid in references.values() if uuid])
                & fields.Domain("company_id", "in", self.env.companies.ids)
                & fields.Domain("model_name", "=", self._name)
                & fields.Domain("method_name", "=", "_process_files")
            )
            states = {
                job.uuid: "interrupted" if job.state == "started" and not _job_worker_is_alive(job) else job.state
                for job in jobs_sudo
            }
        else:
            references = {}
            states = {}
        for batch in self:
            batch.job_state = states.get(references.get(batch.id), "")

    @api.depends("phase", "line_ids.state", "job_state")
    @api.depends_context("lang")
    def _compute_summary(self):
        for batch in self:
            counts = Counter(batch.line_ids.mapped("state"))
            batch.file_count = len(batch.line_ids)
            batch.applied_count = counts["updated"]
            batch.unchanged_count = counts["unchanged"]
            batch.review_count = sum(counts[state] for state in REVIEW_STATES)
            batch.ready_count = counts["ready"]
            batch.ignored_count = counts["ignored"]
            pending = counts["pending_scan"] + counts["uploaded"] if batch.phase == "scanning" else counts["queued"]
            batch.progress = 100 * (batch.file_count - pending) / batch.file_count if batch.file_count else 0
            if batch.phase in BUSY_PHASES and batch.job_state in ("failed", "cancelled", "done", "interrupted", ""):
                batch.state = "interrupted"
            elif batch.phase == "done" and batch.file_count > batch.applied_count + batch.unchanged_count + batch.ignored_count:
                batch.state = "partial"
            else:
                batch.state = batch.phase
            batch.summary = _(
                "Received: %(total)s. Applied: %(applied)s. Already applied: %(unchanged)s. "
                "Need review: %(review)s. Ready: %(ready)s. Not chosen: %(ignored)s."
            ) % {"total": batch.file_count, "applied": batch.applied_count,
                 "unchanged": batch.unchanged_count, "review": batch.review_count,
                 "ready": batch.ready_count, "ignored": batch.ignored_count}
            if batch.state == "interrupted" and batch.phase == "scanning":
                waiting = counts["pending_scan"] + counts["uploaded"]
                batch.interruption_message = _(
                    "Scanning stopped after %(finished)s of %(total)s files. %(waiting)s are waiting to be scanned. "
                    "Saved results are kept. Resume this batch instead of uploading the file again."
                ) % {"finished": batch.file_count - waiting, "total": batch.file_count, "waiting": waiting}
            elif batch.state == "interrupted":
                batch.interruption_message = _(
                    "Image application stopped. %(finished)s of %(total)s files are applied or already applied; "
                    "%(waiting)s are waiting to apply and %(review)s need review. Saved results are kept. "
                    "Resume this batch instead of uploading the file again."
                ) % {"finished": batch.applied_count + batch.unchanged_count, "total": batch.file_count,
                     "waiting": counts["queued"], "review": batch.review_count}
            else:
                batch.interruption_message = False

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            raise AccessError(_("Create image batches by uploading files."))
        batches = super().create(values_list)
        batches._check_scope()
        return batches

    def write(self, values):
        self._check_scope()
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            if set(values) - {"active", "line_ids"} or any(batch.phase in BUSY_PHASES for batch in self):
                raise AccessError(_("Use the image batch actions to change processing results."))
            if "line_ids" in values:
                self.ensure_one()
                for command in values["line_ids"]:
                    if (len(command) != 3 or command[0] != Command.UPDATE
                            or command[1] not in self.line_ids.ids or not isinstance(command[2], dict)
                            or set(command[2]) - {"selected", "match_code"}):
                        raise AccessError(_("Only review choices for this batch's files can be edited."))
        return super().write(values)

    @api.ondelete(at_uninstall=False)
    def _keep_history(self):
        raise UserError(_("Archive image batches to preserve their files and history."))

    def _check_scope(self):
        if not (self.env.user.has_group("base.group_system")
                or self.env.user.has_group("ab_ecommerce_storefront.group_staff_images")):
            raise AccessError(_("Only administrators can synchronize product images."))
        self.check_access("write")
        for batch in self:
            if batch.company_id not in self.env.companies or batch.website_id.company_id != batch.company_id:
                raise AccessError(_("The image batch must belong to an allowed company and website."))

    def _lock(self):
        self.ensure_one()
        self._check_scope()
        if not self.try_lock_for_update(allow_referencing=True):
            raise UserError(_("This batch is being processed. Refresh and try again shortly."))
        self.invalidate_recordset()

    def _set_job_uuid(self, uuid):
        self._check_scope()
        _internal(self.sudo()).write({"job_uuid": uuid})

    def _queue(self, phase):
        self._check_scope()
        job = self.with_company(self.company_id).with_context(allowed_company_ids=self.company_id.ids).with_delay(
            channel="root.storefront_images", max_retries=3,
            description=_("Process product image batch: %s") % self.name,
        )._process_files(self.generation, phase)
        self._set_job_uuid(job.uuid)

    def _start(self, phase):
        _internal(self).write({"phase": phase, "resume_phase": phase, "generation": self.generation + 1})
        self._log_event(phase)
        self._queue(phase)
        return self.action_open()

    def action_open(self):
        self.ensure_one()
        self._check_scope()
        return {"type": "ir.actions.act_window", "name": _("Image Batch"), "res_model": self._name,
                "res_id": self.id, "views": [(self.env.ref("ab_ecommerce_storefront.image_batch_form").id, "form")],
                "target": "new" if self.env.context.get("ab_image_sync_dialog") else "current",
                "context": dict(self.env.context, dialog_size="xl")}

    def action_open_image_batches(self):
        self._check_scope()
        action = self.env["ir.actions.actions"]._for_xml_id("ab_ecommerce_storefront.image_batch_action")
        action.update(
            target="new" if self.env.context.get("ab_image_sync_dialog") else "current",
            context=dict(self.env.context, search_default_today=0, dialog_size="xl"),
        )
        return action

    def action_scan(self):
        self._lock()
        self._check_paused_application()
        if not self.active or self.phase in (*BUSY_PHASES, "uploading"):
            raise UserError(_("Finish uploading or pause processing before scanning."))
        lines = self.line_ids.filtered(lambda line: line.state not in (*SUCCESS_STATES, "ignored", "queued"))
        if not lines:
            raise UserError(_("There are no files to scan."))
        _internal(lines).write({"state": "pending_scan", "selected": False})
        return self._start("scanning")

    def _check_paused_application(self):
        if self.phase == "paused" and self.resume_phase == "applying" and any(line.state == "queued" for line in self.line_ids):
            raise UserError(_("Resume the paused application before changing file reviews."))

    def action_apply_selected(self):
        self._lock()
        self._check_paused_application()
        if (not self.active or self.phase in (*BUSY_PHASES, "uploading")
                or any(line.state in ("uploaded", "pending_scan") for line in self.line_ids)):
            raise UserError(_("Finish the scan before applying images."))
        lines = self.line_ids.filtered(lambda line: line.selected and line.state == "ready")
        if not lines:
            raise UserError(_("Select at least one ready image."))
        _internal(lines).write({"state": "queued"})
        return self._start("applying")

    def action_pause(self):
        self.ensure_one()
        self._check_scope()
        if self.phase not in BUSY_PHASES:
            raise UserError(_("Only a processing batch can be paused."))
        if not self.pause_requested:
            self._log_event("pause_requested")
        return self.action_open()

    def action_resume(self):
        self._lock()
        if not self.active or self.phase not in (*BUSY_PHASES, "paused"):
            raise UserError(_("Only interrupted or paused work can be resumed."))
        self.invalidate_recordset(["job_state"])
        if self.phase in BUSY_PHASES and self.job_state in ("pending", "enqueued", "started", "wait_dependencies"):
            raise UserError(_("The background task is still active. Refresh to see its progress."))
        job_sudo = self.env["queue.job"].sudo().search(fields.Domain("uuid", "=", self.sudo().job_uuid)
            & fields.Domain("company_id", "=", self.company_id.id)
            & fields.Domain("model_name", "=", self._name), limit=1)
        if job_sudo and job_sudo.state == "started" and not _job_worker_is_alive(job_sudo):
            job_sudo.button_cancelled()
        return self._start(self.resume_phase or "scanning")

    def action_cancel_stopped_task(self):
        self._lock()
        if not self.active or self.phase not in (*BUSY_PHASES, "paused"):
            raise UserError(_("Only interrupted or paused processing can be cancelled."))
        job_sudo = self.env["queue.job"].sudo().search(
            fields.Domain("uuid", "=", self.sudo().job_uuid)
            & fields.Domain("company_id", "=", self.company_id.id)
            & fields.Domain("model_name", "=", self._name)
            & fields.Domain("method_name", "=", "_process_files"), limit=1,
        )
        if not job_sudo:
            raise UserError(_("The background task could not be found for this batch."))
        job_sudo = job_sudo.try_lock_for_update(allow_referencing=True)
        if not job_sudo:
            raise UserError(_("The background task is busy. Refresh and try again shortly."))
        job_sudo.invalidate_recordset([
            "state", "worker_pid", "date_started", "uuid", "company_id",
            "model_name", "method_name", "records",
        ])
        if (
            job_sudo.uuid != self.sudo().job_uuid or job_sudo.company_id != self.company_id
            or job_sudo.model_name != self._name or job_sudo.method_name != "_process_files"
            or job_sudo.records._name != self._name or job_sudo.records.ids != self.ids
        ):
            raise AccessError(_("The background task does not belong to this image batch."))
        if job_sudo.state != "failed" and (
            job_sudo.state != "started" or _job_worker_is_alive(job_sudo)
        ):
            raise UserError(_("Only a failed task or a task whose worker has stopped can be cancelled."))
        job_sudo.button_cancelled()
        _internal(self).write({
            "phase": "paused",
            "resume_phase": self.resume_phase or (self.phase if self.phase in BUSY_PHASES else "scanning"),
            "generation": self.generation + 1,
        })
        self._log_event("task_cancelled")
        return self.action_open()

    def action_review_files(self):
        self.ensure_one()
        self._check_scope()
        return {"type": "ir.actions.act_window", "name": _("Image Files"),
                "res_model": "ab_storefront_image_file", "views": [(False, "list"), (False, "form")],
                "domain": [("batch_id", "=", self.id)],
                "target": "new" if self.env.context.get("ab_image_sync_dialog") else "current",
                "context": dict(self.env.context, search_default_needs_review=1,
                                default_batch_id=self.id, dialog_size="xl")}

    def action_download_review_list(self):
        self.ensure_one()
        self._check_scope()
        lines = self.line_ids.filtered(lambda line: line.state in REVIEW_STATES)
        content = "\n".join("%s\t%s\t%s" % (line.name, line.product_code or line.match_code or "", line.reason) for line in lines)
        attachment_sudo = self.env["ir.attachment"].sudo().create({
            "name": "image-review-%s.txt" % self.id, "type": "binary", "mimetype": "text/plain",
            "datas": base64.b64encode(content.encode("utf-8")), "res_model": self._name, "res_id": self.id,
        })
        return {"type": "ir.actions.act_url", "url": "/web/content/%s?download=true" % attachment_sudo.id,
                "target": "self"}

    def _log_event(self, kind):
        self.ensure_one()
        self._check_scope()
        _internal(self.env["ab_storefront_image_event"]).sudo().create({
            "batch_id": self.id, "kind": kind, "generation": self.generation,
            "actor_id": self.env.uid, "occurred_at": fields.Datetime.now(),
            "received": self.file_count, "applied": self.applied_count, "unchanged": self.unchanged_count,
            "review": self.review_count, "ready": self.ready_count, "ignored": self.ignored_count,
            "connection_errors": len(self.line_ids.filtered(lambda line: line.state == "connection_error")),
        })

    def _process_files(self, generation, phase):
        self.ensure_one()
        self._check_scope()
        if not self.try_lock_for_update(allow_referencing=True):
            raise RetryableJobError(_("Image batch is busy."), seconds=10)
        self.invalidate_recordset()
        if self.generation != generation or self.phase != phase or not self.active:
            return
        if self.pause_requested:
            _internal(self).write({"resume_phase": phase, "phase": "paused", "generation": generation + 1})
            self._log_event("paused")
            return
        state = "pending_scan" if phase == "scanning" else "queued"
        lines = self.env["ab_storefront_image_file"].search(
            fields.Domain("batch_id", "=", self.id) & fields.Domain("state", "=", state),
            order="id", limit=25 if phase == "scanning" else 10,
        )
        lookup_cache = {}
        for line in lines:
            try:
                with self.env.cr.savepoint():
                    if phase == "scanning":
                        line._scan(lookup_cache)
                    else:
                        line._apply(lookup_cache)
            except (SerializationFailure, DeadlockDetected, RetryableJobError):
                raise
            except Exception:
                _logger.exception("Image batch file processing failed: batch=%s file=%s", self.id, line.id)
                line.invalidate_recordset()
                line._result("error", "error", "scan" if phase == "scanning" else "apply")
        if self.env["ab_storefront_image_file"].search_count(
            fields.Domain("batch_id", "=", self.id) & fields.Domain("state", "=", state), limit=1,
        ):
            self._log_event("scan_progress" if phase == "scanning" else "apply_progress")
            self._queue(phase)
        else:
            _internal(self).write({"phase": "review" if phase == "scanning" else "done"})
            self._set_job_uuid(False)
            self._log_event("scan_completed" if phase == "scanning" else "apply_completed")


class StorefrontImageFile(models.Model):
    _name = "ab_storefront_image_file"
    _description = "Product Image File"
    _order = "id"
    _check_company_auto = True

    batch_id = fields.Many2one("ab_storefront_image_batch", required=True, readonly=True, ondelete="restrict", index=True, check_company=True)
    company_id = fields.Many2one(related="batch_id.company_id", store=True, index=True)
    name = fields.Char(required=True, readonly=True, string="Filename")
    image = fields.Binary(attachment=True, readonly=True, string="Proposed Image")
    before_image = fields.Image(attachment=True, readonly=True, string="Before Image")
    source_checksum = fields.Char(readonly=True)
    current_checksum = fields.Char(readonly=True)
    state = fields.Selection(FILE_STATES, default="uploaded", required=True, readonly=True, index=True)
    issue = fields.Selection(ISSUES, default="uploaded", readonly=True)
    reason = fields.Char(compute="_compute_reason", string="Next Step")
    selected = fields.Boolean(string="Apply", default=False)
    match_code = fields.Char(string="Product Code to Confirm")
    confirmed_code = fields.Char(readonly=True)
    product_code = fields.Char(readonly=True, string="Matched Product Code")
    product_id = fields.Many2one("ab_product", readonly=True, ondelete="restrict", string="Matched Product")
    template_id = fields.Many2one("product.template", readonly=True, check_company=True, ondelete="restrict", string="Website Product")
    current_image = fields.Image(related="template_id.image_1920", string="Current Image")
    eplus_item_id = fields.Integer(readonly=True)
    attempt_ids = fields.One2many("ab_storefront_image_attempt", "file_id", readonly=True)
    candidate_ids = fields.Many2many("ab_storefront_image_file", compute="_compute_candidates", string="Matching Images")

    _unique_path = models.Constraint("UNIQUE(batch_id, name)", "Each file path must be unique within its batch.")

    @api.depends("issue")
    @api.depends_context("lang")
    def _compute_reason(self):
        labels = dict(self._fields["issue"]._description_selection(self.env))
        for line in self:
            line.reason = labels.get(line.issue, "")

    @api.depends("product_code", "batch_id.line_ids.product_code", "batch_id.line_ids.state")
    def _compute_candidates(self):
        for line in self:
            line.candidate_ids = (line | line._peers()) if line.product_code else self.browse()

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            raise AccessError(_("Image files can only be added by uploading them."))
        lines = super().create(values_list)
        lines.batch_id._check_scope()
        return lines

    def write(self, values):
        self.batch_id._check_scope()
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            for batch in self.batch_id:
                batch._lock()
            if set(values) - {"selected", "match_code"} or any(
                line.batch_id.phase in (*BUSY_PHASES, "uploading") or line.state in (*SUCCESS_STATES, "queued") for line in self
            ):
                raise AccessError(_("Use the review actions to change image results."))
            if values.get("selected") and any(line.state != "ready" for line in self):
                raise UserError(_("Only ready images can be selected for application."))
        return super().write(values)

    @api.ondelete(at_uninstall=False)
    def _keep_history(self):
        raise UserError(_("Keep image files with their batch history."))

    def _result(self, state, issue, operation, **values):
        self.ensure_one()
        self.batch_id._check_scope()
        if operation == "scan":
            values.setdefault("before_image", False)
        values.update(state=state, issue=issue, selected=state == "ready")
        _internal(self).write(values)
        _internal(self.env["ab_storefront_image_attempt"]).sudo().create({
            "file_id": self.id, "operation": operation, "state": state, "issue": issue,
            "actor_id": self.env.uid, "attempted_at": fields.Datetime.now(), "source_checksum": self.source_checksum,
            "previous_checksum": self.current_checksum, "product_code": self.product_code,
        })

    def _entry(self, root, filename):
        raw = base64.b64decode(self.with_context(bin_size=False).image or b"")
        path = os.path.join(root, "upload" + os.path.splitext(filename)[1].lower())
        with open(path, "wb") as stream:
            stream.write(raw)
        self.invalidate_recordset(["image"])
        self.env["ir.attachment"].invalidate_model(["datas", "raw", "db_datas"])
        return {"absolute_path": path, "relative_path": self.name, "filename": filename,
                "filename_without_extension": os.path.splitext(filename)[0],
                "parent_directory_names": [], "extension": os.path.splitext(filename)[1].lower(),
                "file_size": len(raw), "checksum": hashlib.sha256(raw).hexdigest()}

    def _service(self):
        return self.env["ab.website.product.image.sync.service"].with_company(self.company_id).with_context(
            allowed_company_ids=self.company_id.ids, website_id=self.batch_id.website_id.id,
            default_company_id=self.company_id.id, default_website_id=self.batch_id.website_id.id,
        )

    def _check_template(self, template):
        if template and ((template.company_id and template.company_id != self.company_id)
                         or (template.website_id and template.website_id != self.batch_id.website_id)):
            raise AccessError(_("The matched product belongs to another company or website."))

    def _resolve(self, lookup_cache=None):
        service = self._service()
        stem = os.path.splitext(os.path.basename(self.name))[0]
        copy_match = re.fullmatch(r"(\d+)\s*-\s*Copy(?:\s*\(\d+\))?", stem, flags=re.I)
        if copy_match and not self.confirmed_code:
            return {"state": "needs_match", "issue": "copy_name", "match_code": copy_match[1]}
        tokens = [self.confirmed_code] if self.confirmed_code else [stem, *self.name.split("/")[:-1]]
        tokens = list(dict.fromkeys(token.strip() for token in tokens if token.strip()))
        products_sudo = self.env["ab_product"].sudo().with_context(active_test=False).search(
            fields.Domain("code", "in", tokens) | fields.Domain("barcode_ids.name", "in", tokens),
        )
        if len(products_sudo) > 1:
            return {"state": "needs_match", "issue": "conflict"}
        if products_sudo:
            matches, conflicts = products_sudo._website_template_candidates()
            if conflicts:
                return {"state": "needs_match", "issue": "conflict"}
            template = matches.get(products_sudo.id)
            try:
                self._check_template(template)
            except AccessError:
                return {"state": "needs_match", "issue": "scope"}
            return {"state": "ready", "issue": "ready", "product_id": products_sudo.id,
                    "product_code": products_sudo.code, "template_id": template.id if template else False,
                    "eplus_item_id": False, "current_checksum": service._template_image_sha256(template)}
        code = self.confirmed_code or stem
        lookup_cache = lookup_cache if lookup_cache is not None else {}
        if lookup_cache.get("connection_unavailable"):
            return {"state": "connection_error", "issue": "connection"}
        try:
            if code not in lookup_cache:
                lookup_cache[code] = self.env["ab_eplus_stock_snapshot"]._fetch_image_fallback_catalog([code])
            catalog = lookup_cache[code]
        except (SerializationFailure, DeadlockDetected):
            raise
        except Exception:
            _logger.warning("E-Plus image matching unavailable: batch=%s file=%s", self.batch_id.id, self.id)
            lookup_cache["connection_unavailable"] = True
            return {"state": "connection_error", "issue": "connection"}
        sources = catalog.get(code, [])
        if len(sources) != 1:
            return {"state": "needs_match", "issue": "conflict" if sources else "no_match"}
        try:
            service._validate_fallback_source(sources[0])
            template = service._fallback_template(code, sources[0]["item_id"])
            self._check_template(template)
        except (UserError, AccessError):
            return {"state": "needs_match", "issue": "conflict"}
        return {"state": "ready", "issue": "ready", "product_id": False, "product_code": code,
                "template_id": template.id if template else False, "eplus_item_id": sources[0]["item_id"],
                "current_checksum": service._template_image_sha256(template)}

    def _peers(self):
        return self.batch_id.line_ids.filtered(
            lambda line: line != self and line.product_code and line.product_code == self.product_code
            and line.state not in (*SUCCESS_STATES, "ignored", "invalid")
        )

    def _scan(self, lookup_cache=None):
        self.ensure_one()
        self.batch_id._check_scope()
        with tempfile.TemporaryDirectory(prefix="ab_image_batch_scan_") as root:
            entry = self._entry(root, os.path.basename(self.name))
            if entry["checksum"] != self.source_checksum or not self._service()._validate_image_entry(entry)[0]:
                self._result("invalid", "invalid", "scan")
                return
        result = self._resolve(lookup_cache)
        state, issue = result.pop("state"), result.pop("issue")
        template = self.env["product.template"].browse(result.get("template_id"))
        if template:
            result["before_image"] = template.image_1920
        self._result(state, issue, "scan", **result)
        if state == "ready":
            peers = self._peers()
            if peers:
                for line in peers | self:
                    line._result("choose", "conflict", "scan")

    def _review_lock(self):
        self.ensure_one()
        self.batch_id._lock()
        self.batch_id._check_paused_application()
        if not self.batch_id.active or self.batch_id.phase in (*BUSY_PHASES, "uploading") or self.state in (*SUCCESS_STATES, "queued"):
            raise UserError(_("Wait for processing to finish before reviewing this file."))

    def action_open(self):
        self.ensure_one()
        self.check_access("read")
        self.batch_id._check_scope()
        return {"type": "ir.actions.act_window", "name": _("Review Image"), "res_model": self._name,
                "res_id": self.id, "views": [(self.env.ref("ab_ecommerce_storefront.image_file_form").id, "form")],
                "target": "new" if self.env.context.get("ab_image_sync_dialog") else "current",
                "context": dict(self.env.context, dialog_size="xl")}

    def action_open_batch(self):
        self.check_access("read")
        batch = self.batch_id if self else self.env["ab_storefront_image_batch"].browse(
            self.env.context.get("default_batch_id")
        )
        return batch.action_open()

    def action_confirm_match(self):
        self._review_lock()
        code = (self.match_code or "").strip()
        if not code or len(code) > 100:
            raise UserError(_("Enter a valid product code to confirm."))
        _internal(self).write({"confirmed_code": code, "state": "pending_scan", "selected": False,
                               "product_id": False, "template_id": False, "product_code": False, "eplus_item_id": False})
        return self.batch_id._start("scanning")

    def action_choose_image(self):
        self._review_lock()
        if self.state != "choose" or not self.product_code:
            raise UserError(_("Only a matched image awaiting a choice can be chosen."))
        for peer in self._peers():
            peer._result("ignored", "ignored", "review")
        self._result("ready", "ready", "review")
        return self.batch_id.action_open()

    def action_retry(self):
        return self.action_retry_selected()

    def action_open_product_page(self):
        self.ensure_one()
        self.batch_id._check_scope()
        template = self.template_id
        self._check_template(template)
        if self.state not in SUCCESS_STATES or not template or not template.is_published or not template.website_url:
            raise UserError(_("This image does not have a published product page yet."))
        return {"type": "ir.actions.act_url", "url": template.website_url, "target": "new"}

    def action_retry_selected(self):
        if not self or len(self.batch_id) != 1:
            raise UserError(_("Select files from one batch at a time."))
        self.batch_id._lock()
        self.batch_id._check_paused_application()
        if self.batch_id.phase in (*BUSY_PHASES, "uploading") or not self.batch_id.active:
            raise UserError(_("Wait for processing to finish before reviewing this file."))
        if any(line.state not in REVIEW_STATES for line in self):
            raise UserError(_("Only files requiring review can be retried."))
        _internal(self).write({"state": "pending_scan", "selected": False})
        return self.batch_id._start("scanning")

    def _apply(self, lookup_cache=None):
        self.ensure_one()
        self.batch_id._check_scope()
        service = self._service()
        self.env["ab_product"]._lock_website_sync()
        self.invalidate_recordset()
        if self.state != "queued":
            return
        lookup_cache = lookup_cache if lookup_cache is not None else {}
        resolved = self._resolve(lookup_cache)
        if resolved["state"] != "ready":
            self._result(resolved.pop("state"), resolved.pop("issue"), "apply", **resolved)
            return
        template = self.env["product.template"].browse(resolved.get("template_id"))
        if template:
            if not template.try_lock_for_update():
                raise RetryableJobError(_("The product image is being edited. Retry shortly."), seconds=10)
            template.invalidate_recordset()
            self.env["ir.attachment"].invalidate_model(["datas", "raw", "db_datas"])
            resolved["current_checksum"] = service._template_image_sha256(template)
        if (resolved.get("product_id") != (self.product_id.id or False)
                or resolved.get("eplus_item_id") != self.eplus_item_id
                or (resolved.get("template_id") or False) != (self.template_id.id or False)
                or resolved.get("current_checksum", "") != (self.current_checksum or "")):
            self._result("changed", "changed", "apply")
            return
        from .staff_permissions import _managed_staff

        if _managed_staff(self.env):
            if not template:
                raise AccessError(_("Create the website product before applying its image."))
            self._check_template(template)
            template.check_access("write")
            template.write({"image_1920": self.with_context(bin_size=False).image})
            self._result("updated", "updated", "apply", template_id=template.id)
            return
        with tempfile.TemporaryDirectory(prefix="ab_image_batch_apply_") as root:
            entry = self._entry(root, os.path.basename(self.name))
            if entry["checksum"] != self.source_checksum or not service._validate_image_entry(entry)[0]:
                self._result("invalid", "invalid", "apply")
                return
            report_line = service._report_line(
                product=self.product_id, status="matched", image_entry=entry,
                current_checksum=self.current_checksum,
            )
            report_line.update(product_code=self.product_code, eplus_item_id=self.eplus_item_id)
            plan = {"image_root": root, "report": [report_line], "summary": service._new_summary(1, 1)}
            if not self.product_id:
                try:
                    plan["fallback_catalog"] = lookup_cache[self.product_code]
                except (SerializationFailure, DeadlockDetected):
                    raise
                except Exception:
                    self._result("connection_error", "connection", "apply")
                    return
            result = service.apply_sync_plan(plan, publish_requested=True)
        state = result["report"][0]["status"]
        if state not in SUCCESS_STATES:
            self._result("error", "error", "apply")
            return
        template_sudo = self.product_id._website_template_candidates()[0].get(self.product_id.id) if self.product_id else service._fallback_template(self.product_code, self.eplus_item_id)
        self._check_template(template_sudo)
        if not self.template_id:
            template_sudo.write({"company_id": self.company_id.id, "website_id": self.batch_id.website_id.id})
        self._result(state, state, "apply", template_id=template_sudo.id)


class StorefrontImageAttempt(models.Model):
    _name = "ab_storefront_image_attempt"
    _description = "Product Image Processing Attempt"
    _order = "id desc"

    file_id = fields.Many2one("ab_storefront_image_file", required=True, readonly=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="file_id.company_id", store=True, index=True)
    operation = fields.Selection([("scan", "Scan"), ("review", "Review"), ("apply", "Apply")], readonly=True, required=True)
    state = fields.Selection(FILE_STATES, readonly=True, required=True)
    issue = fields.Selection(ISSUES, readonly=True)
    actor_id = fields.Many2one("res.users", required=True, readonly=True)
    attempted_at = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True, string="Time")
    product_code = fields.Char(readonly=True)
    source_checksum = fields.Char(readonly=True)
    previous_checksum = fields.Char(readonly=True)

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            raise AccessError(_("Image attempt history is recorded by processing actions only."))
        return super().create(values_list)

    def write(self, values):
        raise AccessError(_("Image attempt history cannot be changed."))

    @api.ondelete(at_uninstall=False)
    def _keep_history(self):
        raise UserError(_("Image attempt history cannot be removed."))


class StorefrontImageEvent(models.Model):
    _name = "ab_storefront_image_event"
    _description = "Product Image Batch Activity"
    _order = "id desc"

    batch_id = fields.Many2one("ab_storefront_image_batch", required=True, readonly=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="batch_id.company_id", store=True, index=True)
    kind = fields.Selection(EVENTS, required=True, readonly=True, string="Activity")
    generation = fields.Integer(readonly=True)
    actor_id = fields.Many2one("res.users", required=True, readonly=True, string="Performed By")
    occurred_at = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True, string="Time")
    received = fields.Integer(readonly=True, string="Received")
    applied = fields.Integer(readonly=True, string="Applied")
    unchanged = fields.Integer(readonly=True, string="Already Applied")
    review = fields.Integer(readonly=True, string="Need Review")
    ready = fields.Integer(readonly=True, string="Ready")
    ignored = fields.Integer(readonly=True, string="Not Chosen")
    connection_errors = fields.Integer(readonly=True, string="Connection Errors")
    summary = fields.Char(compute="_compute_summary", string="Result")

    @api.depends("received", "applied", "unchanged", "review", "ready", "ignored", "connection_errors")
    @api.depends_context("lang")
    def _compute_summary(self):
        for event in self:
            event.summary = _(
                "Received %(received)s; applied %(applied)s; already applied %(unchanged)s; "
                "need review %(review)s; ready %(ready)s; not chosen %(ignored)s; E-Plus connection errors %(connection)s."
            ) % {"received": event.received, "applied": event.applied, "unchanged": event.unchanged,
                 "review": event.review, "ready": event.ready, "ignored": event.ignored,
                 "connection": event.connection_errors}

    @api.model_create_multi
    def create(self, values_list):
        if self.env.context.get("ab_image_sync_internal") is not _INTERNAL:
            raise AccessError(_("Image activity is recorded by processing actions only."))
        return super().create(values_list)

    def write(self, values):
        raise AccessError(_("Image activity history cannot be changed."))

    @api.ondelete(at_uninstall=False)
    def _keep_history(self):
        raise UserError(_("Image activity history cannot be removed."))
