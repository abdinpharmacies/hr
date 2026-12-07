from odoo import api, fields, models
from odoo.addons.integration_queue_job.exception import RetryableJobError
from odoo.exceptions import AccessError, UserError

from .barcode_update import BarcodeSourceError, _INTERNAL, _check_manager, _internal


ACTIVE_STATES = ("queued", "running", "paused")


class StorefrontBarcodeRun(models.Model):
    _name = "ab_storefront_barcode_run"
    _description = "Storefront Barcode Check"
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    website_id = fields.Many2one("website", readonly=True, check_company=True)
    scope = fields.Selection([
        ("website", "Website Products"), ("all", "All Linked Products"), ("selected", "Selected Products"),
    ], required=True, readonly=True)
    source = fields.Selection([
        ("replica", "Abdin Products (Replication)"), ("eplus", "E-Plus"),
    ], required=True, readonly=True, string="Barcode Source")
    selected_template_ids = fields.Many2many(
        "product.template", readonly=True, check_company=True, string="Selected Products",
    )
    batch_size = fields.Integer(default=100, required=True, readonly=True, string="Products Per Batch")
    state = fields.Selection([
        ("queued", "Queued"), ("running", "Running"), ("paused", "Paused"), ("stopped", "Stopped"),
        ("review", "Ready for Review"), ("done", "Completed"), ("failed", "Failed"),
    ], required=True, readonly=True, default="queued")
    phase = fields.Selection([
        ("snapshot", "Preparing Products"), ("scan", "Checking Barcodes"), ("apply", "Applying Updates"),
    ], required=True, readonly=True, default="snapshot")
    item_ids = fields.One2many("ab_storefront_barcode_run_item", "run_id", readonly=True, string="Check Results")
    snapshot_cursor = fields.Integer(readonly=True)
    snapshot_max_id = fields.Integer(readonly=True)
    checkpoint = fields.Integer(readonly=True)
    total_count = fields.Integer(readonly=True, string="Products")
    checked_count = fields.Integer(readonly=True, string="Checked")
    ready_count = fields.Integer(readonly=True, string="Needs Update")
    unchanged_count = fields.Integer(readonly=True, string="Matching Barcodes")
    conflict_count = fields.Integer(readonly=True, string="Conflicts")
    failed_count = fields.Integer(readonly=True, string="Failed Products")
    applied_count = fields.Integer(readonly=True, string="Updated Products")
    apply_total = fields.Integer(readonly=True)
    apply_processed = fields.Integer(readonly=True)
    allow_clear = fields.Boolean(readonly=True, string="Confirm Clearing Empty Source Barcodes")
    applied_by = fields.Many2one("res.users", readonly=True, string="Approved By")
    applied_at = fields.Datetime(readonly=True, string="Approved At")
    finished_at = fields.Datetime(readonly=True, string="Finished At")
    last_product = fields.Char(readonly=True, string="Last Product")
    last_error = fields.Text(readonly=True, string="Last Error")

    _active_operator = models.UniqueIndex(
        "(company_id, create_uid) WHERE state IN ('queued', 'running', 'paused')",
        "Stop your current barcode check before starting another one.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Use the barcode dashboard to start a check."))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Barcode check progress is managed by its workflow."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Barcode update history cannot be deleted."))

    def _check_run(self, operate=False):
        _check_manager(self.env)
        self.check_access("read")
        for run in self:
            if run.company_id != self.env.company:
                raise AccessError(self.env._("Switch to the barcode check company before opening this run."))
            if operate and run.create_uid != self.env.user:
                raise AccessError(self.env._("Only the user who started this check can control or apply it."))

    @api.model
    def _scope_domain(self, scope="website", website_id=False, template_ids=None):
        _check_manager(self.env)
        if scope not in ("website", "all", "selected"):
            raise UserError(self.env._("Choose a valid barcode product scope."))
        websites = self.env["website"].search(fields.Domain("company_id", "=", self.env.company.id))
        website = websites.filtered(lambda row: row.id == website_id) if website_id else websites[:1]
        if scope == "website" and not website:
            raise AccessError(self.env._("Select a website from the current company."))
        domain = (
            fields.Domain("ab_product_id", "!=", False)
            & fields.Domain("company_id", "in", [False, self.env.company.id])
            & (fields.Domain("website_id", "=", False) | fields.Domain("website_id.company_id", "=", self.env.company.id))
        )
        if scope == "website":
            domain &= fields.Domain("website_id", "in", [False, website.id])
        if scope == "selected":
            if (not isinstance(template_ids, (list, tuple)) or not template_ids or len(template_ids) > 1000
                    or any(type(value) is not int or value <= 0 for value in template_ids)):
                raise UserError(self.env._("Select between 1 and 1000 existing linked products."))
            templates = self.env["product.template"].browse(template_ids).exists()
            templates.check_access("read")
            if len(templates) != len(set(template_ids)) or any(
                not template.ab_product_id or (template.company_id and template.company_id != self.env.company)
                or (template.website_id and template.website_id.company_id != self.env.company) for template in templates
            ):
                raise AccessError(self.env._("Select linked products from the current company."))
            domain &= fields.Domain("id", "in", templates.ids)
        return domain, website, websites

    @api.model
    def action_open_console(self, template_ids=None):
        _check_manager(self.env)
        if template_ids:
            self._scope_domain("selected", template_ids=template_ids)
        return {
            "type": "ir.actions.client", "name": self.env._("Product Barcode Checks"),
            "tag": "ab_ecommerce_storefront.barcode_dashboard",
            "params": {"scope": "selected" if template_ids else "website", "template_ids": template_ids or []},
        }

    @api.model
    def dashboard(self, run_id=False, scope="website", website_id=False, template_ids=None):
        domain, website, websites = self._scope_domain(scope, website_id, template_ids)
        run_domain = (fields.Domain("company_id", "=", self.env.company.id)
                      & fields.Domain("create_uid", "=", self.env.uid) & fields.Domain("scope", "=", scope))
        if scope == "website":
            run_domain &= fields.Domain("website_id", "=", website.id)
        run = self.browse(run_id).exists() if run_id else self.search(run_domain, limit=1)
        if run:
            run._check_run()
        return {
            "population": self.env["product.template"].search_count(domain), "website_id": website.id,
            "websites": [{"id": row.id, "name": row.name} for row in websites],
            "run": run.get_status() if run else False,
            "active_run_id": self.search(
                fields.Domain("company_id", "=", self.env.company.id) & fields.Domain("create_uid", "=", self.env.uid)
                & fields.Domain("state", "in", ACTIVE_STATES), limit=1,
            ).id,
        }

    @api.model
    def start_check(self, scope="website", website_id=False, source="replica", batch_size=100, template_ids=None):
        domain, website, websites = self._scope_domain(scope, website_id, template_ids)
        self.env["product.template"].check_access("write")
        if source not in ("replica", "eplus") or type(batch_size) is not int or not 1 <= batch_size <= 100:
            raise UserError(self.env._("Choose a barcode source and a batch size from 1 to 100."))
        if self.search_count(fields.Domain("company_id", "=", self.env.company.id)
                             & fields.Domain("create_uid", "=", self.env.uid) & fields.Domain("state", "in", ACTIVE_STATES)):
            raise UserError(self.env._("Stop your current barcode check before starting another one."))
        products = self.env["product.template"]
        last = products.search(domain, order="id desc", limit=1)
        if not last:
            raise UserError(self.env._("There are no linked products in this scope."))
        run_sudo = _internal(self.sudo()).create({
            "name": self.env._("Barcode check %s", fields.Datetime.now()), "scope": scope,
            "website_id": website.id if scope == "website" else False, "company_id": self.env.company.id,
            "source": source, "batch_size": batch_size, "snapshot_max_id": last.id,
            "selected_template_ids": [fields.Command.set(template_ids if scope == "selected" else [])],
            "total_count": products.search_count(domain),
        })
        run = self.browse(run_sudo.id)
        run._enqueue()
        return run.id

    def _enqueue(self):
        self.ensure_one()
        self.with_user(self.create_uid).with_context(allowed_company_ids=self.company_id.ids).with_delay(
            identity_key=f"barcode-check-{self.id}-{self.checkpoint}", max_retries=3,
            description=self.env._("Process product barcode check"),
        )._process_checkpoint()

    def _notify(self):
        self.env["bus.bus"]._sendone(
            f"ab_ecommerce_storefront.barcodes.{self.create_uid.id}.{self.company_id.id}",
            "ab_ecommerce_storefront/barcodes_updated", {"run_id": self.id},
        )

    def _refresh_counts(self):
        counts = dict(self.env["ab_storefront_barcode_run_item"]._read_group(
            fields.Domain("run_id", "=", self.id), ["status"], ["__count"],
        ))
        _internal(self.sudo()).write({
            "checked_count": sum(count for status, count in counts.items() if status != "pending"),
            "ready_count": counts.get("ready", 0), "unchanged_count": counts.get("unchanged", 0),
            "conflict_count": counts.get("conflict", 0), "failed_count": counts.get("failed", 0),
            "applied_count": counts.get("applied", 0),
        })

    def _snapshot(self):
        domain, website, websites = self._scope_domain(self.scope, self.website_id.id, self.selected_template_ids.ids)
        products = self.env["product.template"].search(
            domain & fields.Domain("id", ">", self.snapshot_cursor) & fields.Domain("id", "<=", self.snapshot_max_id),
            order="id", limit=1000,
        )
        if products:
            _internal(self.env["ab_storefront_barcode_run_item"].sudo()).create([
                {"run_id": self.id, "template_id": product.id, "name": product.display_name} for product in products
            ])
            _internal(self.sudo()).write({"snapshot_cursor": products[-1].id})
        else:
            _internal(self.sudo()).write({"phase": "scan", "total_count": self.env["ab_storefront_barcode_run_item"].search_count(fields.Domain("run_id", "=", self.id))})

    def _scan(self):
        items = self.env["ab_storefront_barcode_run_item"].search(
            fields.Domain("run_id", "=", self.id) & fields.Domain("status", "=", "pending"), limit=self.batch_size,
        )
        if not items:
            _internal(self.sudo()).write({"state": "review", "finished_at": fields.Datetime.now()})
            return
        templates = self.env["product.template"].with_context(active_test=False).search(
            fields.Domain("id", "in", items.template_id.ids),
        )._filtered_access("write")
        valid = templates.filtered(lambda template: template.ab_product_id and len(template.product_variant_ids) == 1
                                   and (not template.company_id or template.company_id == self.company_id)
                                   and (not template.website_id or template.website_id.company_id == self.company_id))
        invalid = items.filtered(lambda item: item.template_id not in valid)
        if invalid:
            _internal(invalid.sudo()).write({"status": "failed", "issue": self.env._("The product is unavailable or cannot be updated with your permissions.")})
        if valid:
            update = self.env["ab_storefront_barcode_update"].create({
                "template_ids": [fields.Command.set(valid.ids)], "source": self.source,
            })
            update.action_preview()
            lines = {line.template_id.id: line for line in update.line_ids}
            for item in items - invalid:
                line = lines[item.template_id.id]
                template = item.template_id
                pinned = (template.ab_barcode_verified and template.ab_barcode_value == line.new_barcode
                          and template.ab_barcode_product_code == line.product_code
                          and template.ab_barcode_eplus_serial == line.eplus_serial)
                master_barcode = template.ab_product_id.barcode_ids.filtered("name")[:1].name or False
                changed = (line.old_barcode != line.new_barcode
                           or (self.source == "replica" and template.ab_barcode_verified)
                           or (self.source == "eplus" and not pinned and master_barcode != line.new_barcode))
                _internal(item.sudo()).write({
                    "status": "conflict" if line.issue else "ready" if changed else "unchanged",
                    "preview_line_id": line.id, "old_barcode": line.old_barcode, "new_barcode": line.new_barcode,
                    "would_clear": bool(line.old_barcode and not line.new_barcode), "issue": line.issue,
                })
        _internal(self.sudo()).write({"last_product": items[-1].name})
        self._refresh_counts()

    def _apply_domain(self):
        domain = fields.Domain("run_id", "=", self.id) & fields.Domain("status", "=", "ready")
        if not self.allow_clear:
            domain &= fields.Domain("would_clear", "=", False)
        return domain

    def _apply_batch(self):
        items = self.env["ab_storefront_barcode_run_item"].search(self._apply_domain(), order="id", limit=self.batch_size)
        if not items:
            _internal(self.sudo()).write({"state": "review" if self.ready_count else "done", "finished_at": fields.Datetime.now()})
            return
        try:
            with self.env.cr.savepoint():
                update = self.env["ab_storefront_barcode_update"].create({
                    "template_ids": [fields.Command.set(items.template_id.ids)],
                    "source": self.source, "allow_clear": self.allow_clear,
                })
                update.action_preview()
                lines = {line.template_id.id: line for line in update.line_ids}
                for item in items:
                    line = lines[item.template_id.id]
                    if line.issue or any(line[field] != item.preview_line_id[field] for field in (
                        "old_barcode", "new_barcode", "product_code", "eplus_serial", "source_barcodes",
                    )):
                        raise UserError(self.env._("The source or product changed after preview. Open a new barcode update."))
                update.action_apply()
                _internal(items.sudo()).write({"status": "applied", "applied_update_id": update.id, "issue": False})
        except BarcodeSourceError:
            raise
        except (UserError, AccessError) as error:
            _internal(items.sudo()).write({"status": "conflict", "issue": str(error)})
        _internal(self.sudo()).write({"apply_processed": self.apply_processed + len(items), "last_product": items[-1].name})
        self._refresh_counts()

    def _process_checkpoint(self):
        self.ensure_one()
        self._check_run(operate=True)
        if not self.try_lock_for_update(allow_referencing=True):
            raise RetryableJobError(self.env._("These products are being updated. Try again shortly."), seconds=5)
        self.invalidate_recordset()
        if self.state not in ("queued", "running"):
            return
        _internal(self.sudo()).write({"state": "running"})
        try:
            with self.env.cr.savepoint():
                if self.phase == "snapshot":
                    self._snapshot()
                elif self.phase == "scan":
                    self._scan()
                else:
                    self._apply_batch()
        except (UserError, AccessError) as error:
            _internal(self.sudo()).write({"state": "failed", "last_error": str(error)})
        if self.state == "running":
            _internal(self.sudo()).write({"checkpoint": self.checkpoint + 1})
            self._enqueue()
        self._notify()

    def _request_control(self, state):
        self.ensure_one()
        self._check_run(operate=True)
        if self.try_lock_for_update(allow_referencing=True):
            return self._apply_control(state)
        self.with_delay(priority=0, max_retries=3, description=self.env._("Control product barcode check"))._apply_control(state)
        return False

    def _apply_control(self, state):
        self.ensure_one()
        self._check_run(operate=True)
        if state not in ("paused", "stopped"):
            raise UserError(self.env._("Invalid barcode check control."))
        if not self.try_lock_for_update(allow_referencing=True):
            raise RetryableJobError(self.env._("These products are being updated. Try again shortly."), seconds=5)
        self.invalidate_recordset()
        if self.state in ("queued", "running", "paused", "failed"):
            _internal(self.sudo()).write({"state": state})
            self._notify()
        return True

    def action_pause(self):
        return self._request_control("paused")

    def action_stop(self):
        return self._request_control("stopped")

    def action_resume(self):
        self.ensure_one()
        self._check_run(operate=True)
        if not self.try_lock_for_update(allow_referencing=True):
            raise UserError(self.env._("These products are being updated. Try again shortly."))
        self.invalidate_recordset()
        if self.state not in ("paused", "stopped", "failed"):
            raise UserError(self.env._("This barcode check cannot be resumed in its current state."))
        if self.search_count(fields.Domain("id", "!=", self.id) & fields.Domain("company_id", "=", self.company_id.id)
                             & fields.Domain("create_uid", "=", self.env.uid) & fields.Domain("state", "in", ACTIVE_STATES)):
            raise UserError(self.env._("Stop your current barcode check before starting another one."))
        _internal(self.sudo()).write({"state": "queued", "checkpoint": self.checkpoint + 1, "last_error": False, "finished_at": False})
        self._enqueue()
        self._notify()
        return True

    def action_apply_ready(self, allow_clear=False):
        self.ensure_one()
        self._check_run(operate=True)
        if type(allow_clear) is not bool:
            raise UserError(self.env._("Choose whether empty source barcodes may be cleared."))
        if not self.try_lock_for_update(allow_referencing=True):
            raise UserError(self.env._("These products are being updated. Try again shortly."))
        self.invalidate_recordset()
        if self.state not in ("review", "done") or not self.ready_count:
            raise UserError(self.env._("Complete the barcode check and review its changes before applying."))
        _internal(self.sudo()).write({"allow_clear": allow_clear})
        total = self.env["ab_storefront_barcode_run_item"].search_count(self._apply_domain())
        if not total:
            raise UserError(self.env._("Confirm clearing empty source barcodes before applying this update."))
        _internal(self.sudo()).write({
            "phase": "apply", "state": "queued", "apply_total": total, "apply_processed": 0,
            "applied_by": self.env.uid, "applied_at": fields.Datetime.now(), "finished_at": False,
            "checkpoint": self.checkpoint + 1, "last_error": False,
        })
        self._enqueue()
        self._notify()
        return True

    def get_status(self):
        self.ensure_one()
        self._check_run()
        labels = dict(self._fields["state"]._description_selection(self.env))
        phases = dict(self._fields["phase"]._description_selection(self.env))
        sources = dict(self._fields["source"]._description_selection(self.env))
        total = self.apply_total if self.phase == "apply" else self.total_count
        processed = self.apply_processed if self.phase == "apply" else self.checked_count
        return {
            "id": self.id, "name": self.name, "state": self.state, "state_label": labels[self.state],
            "phase": self.phase, "phase_label": phases[self.phase], "total": self.total_count, "checked": self.checked_count,
            "ready": self.ready_count, "unchanged": self.unchanged_count, "conflicts": self.conflict_count,
            "failed": self.failed_count, "applied": self.applied_count, "remaining": max(total - processed, 0),
            "percent": min(100, 100 * processed / total) if total else 0,
            "snapshot_count": self.env["ab_storefront_barcode_run_item"].search_count(fields.Domain("run_id", "=", self.id)) if self.phase == "snapshot" else self.total_count,
            "source": self.source, "source_label": sources[self.source], "batch_size": self.batch_size, "last_product": self.last_product or "",
            "error": self.last_error or "", "can_operate": self.create_uid == self.env.user,
            "apply_processed": self.apply_processed, "apply_total": self.apply_total,
        }

    def action_open_progress(self):
        self.ensure_one()
        self._check_run()
        return {
            "type": "ir.actions.client", "name": self.env._("Product Barcode Checks"),
            "tag": "ab_ecommerce_storefront.barcode_dashboard",
            "params": {"run_id": self.id, "scope": self.scope, "website_id": self.website_id.id,
                       "template_ids": self.selected_template_ids.ids},
        }


class StorefrontBarcodeRunItem(models.Model):
    _name = "ab_storefront_barcode_run_item"
    _description = "Storefront Barcode Check Result"
    _order = "id"
    _check_company_auto = True

    run_id = fields.Many2one("ab_storefront_barcode_run", required=True, index=True, ondelete="restrict", check_company=True)
    company_id = fields.Many2one(related="run_id.company_id", store=True, index=True)
    template_id = fields.Many2one("product.template", required=True, ondelete="restrict", check_company=True, string="Product")
    name = fields.Char(readonly=True, string="Product Name")
    status = fields.Selection([
        ("pending", "Pending"), ("ready", "Needs Update"), ("unchanged", "Matching"),
        ("conflict", "Conflict"), ("failed", "Failed"), ("applied", "Updated"),
    ], required=True, default="pending", readonly=True, index=True)
    preview_line_id = fields.Many2one("ab_storefront_barcode_update_line", readonly=True, ondelete="restrict", check_company=True)
    applied_update_id = fields.Many2one("ab_storefront_barcode_update", readonly=True, ondelete="restrict", check_company=True)
    old_barcode = fields.Char(readonly=True, string="Current Barcode")
    new_barcode = fields.Char(readonly=True, string="Source Barcode")
    would_clear = fields.Boolean(readonly=True)
    issue = fields.Char(readonly=True, string="Details")

    _unique_product = models.Constraint("UNIQUE(run_id, template_id)", "Each product can only appear once per barcode check.")

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Barcode check results are managed by the check workflow."))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get("ab_storefront_barcode_internal") is not _INTERNAL:
            raise AccessError(self.env._("Barcode check results are managed by the check workflow."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Barcode update history cannot be deleted."))
