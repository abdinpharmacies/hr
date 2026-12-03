import base64
import hashlib
import io
from datetime import datetime, timedelta
from unittest.mock import patch

from PIL import Image

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import mute_logger
from odoo.addons.integration_queue_job.exception import RetryableJobError
from odoo.addons.integration_queue_job.job import Job

from ..models.image_sync_batch import _internal


@tagged("post_install", "-at_install")
class TestStorefrontImageBatch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("ir_attachment.location", "db")
        cls.admin = cls.env.ref("base.user_admin")
        cls.company = cls.admin.company_id
        cls.website = cls.env["website"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.ordinary = new_test_user(cls.env, login="image_batch_ordinary", groups="base.group_user")
        cls.other_company = cls.env["res.company"].create({"name": "Image Batch Other Company"})
        cls.other_website = cls.env["website"].create({"name": "Image Batch Other Website", "company_id": cls.other_company.id})
        cls.admin.write({"company_ids": [Command.link(cls.other_company.id)]})

    def setUp(self):
        super().setUp()
        self.Batch = self.env["ab_storefront_image_batch"].with_user(self.admin).with_context(allowed_company_ids=self.company.ids)
        self.File = self.env["ab_storefront_image_file"].with_user(self.admin).with_context(allowed_company_ids=self.company.ids)
        self.external = patch.object(type(self.env["ab_eplus_stock_snapshot"]), "_fetch_image_fallback_catalog", return_value={}).start()
        self.addCleanup(patch.stopall)

    def _payload(self, color="red"):
        stream = io.BytesIO()
        Image.new("RGB", (20, 20), color).save(stream, format="PNG")
        return stream.getvalue()

    def _batch(self, name="Batch"):
        return _internal(self.Batch).create({"name": name, "company_id": self.company.id,
                                             "website_id": self.website.id, "phase": "review"}).with_context(ab_image_sync_internal=None)

    def _file(self, batch, name, color="red", payload=None):
        raw = payload if payload is not None else self._payload(color)
        return _internal(self.File.with_context(allowed_company_ids=batch.company_id.ids)).create({"batch_id": batch.id, "name": name,
                                            "image": base64.b64encode(raw), "source_checksum": hashlib.sha256(raw).hexdigest()}).with_context(ab_image_sync_internal=None)

    def _product(self, code, published=True, color="blue"):
        product = self.env["ab_product"].sudo().with_context(install_mode=True).create({"product_card_name": code, "code": code,
                                                        "default_price": 25, "website_sale_available": True})
        template = self.env["product.template"].sudo().create({"name": code, "default_code": code,
            "ab_product_id": product.id, "list_price": 25, "is_published": published,
            "company_id": self.company.id, "image_1920": base64.b64encode(self._payload(color))})
        return product, template

    def _scan(self, batch):
        with patch.object(type(batch), "_queue"):
            batch.action_scan()
            while batch.line_ids.filtered(lambda line: line.state == "pending_scan"):
                batch._process_files(batch.generation, "scanning")

    def _apply(self, batch):
        with patch.object(type(batch), "_queue"):
            batch.action_apply_selected()
            while batch.line_ids.filtered(lambda line: line.state == "queued"):
                batch._process_files(batch.generation, "applying")

    def test_reopen_image_dialog_returns_to_latest_batch_in_company(self):
        product = self.env["ab_product"].with_user(self.admin).with_context(allowed_company_ids=self.company.ids)
        first = self._batch("First session")
        action = product.action_open_sync_images_wizard()
        self.assertEqual(action["res_model"], "ab_storefront_image_batch")
        self.assertEqual(action["res_id"], first.id)
        self.assertEqual(action["target"], "new")

        latest = self._batch("Latest session")
        self.assertEqual(product.action_open_sync_images_wizard()["res_id"], latest.id)

        other_batch = _internal(self.Batch.with_context(allowed_company_ids=self.other_company.ids)).create({
            "name": "Other company session", "company_id": self.other_company.id,
            "website_id": self.other_website.id, "phase": "review",
        })
        self.assertEqual(product.action_open_sync_images_wizard()["res_id"], latest.id)
        other_product = product.with_context(allowed_company_ids=self.other_company.ids)
        self.assertEqual(other_product.action_open_sync_images_wizard()["res_id"], other_batch.id)

    def test_upload_is_not_application_and_survives_wizard_cleanup(self):
        wizard = self.env["ab.website.sale.add.many.by.codes.wizard"].with_user(self.admin).create({"source_mode": "folder"})
        wizard._start_image_upload("folder", "Photos")
        raw = self._payload()
        wizard._save_image_file(io.BytesIO(raw), "Photos/123.png", len(raw))
        wizard._finish_image_upload()
        batch = wizard.image_batch_id
        wizard.unlink()
        self.assertTrue(batch.exists())
        self.assertEqual(batch.line_ids.state, "uploaded")
        self.assertEqual(base64.b64decode(batch.line_ids.image), raw)
        self.assertEqual(batch.applied_count, 0)
        self.assertFalse(batch.line_ids.attempt_ids)

    def test_exact_match_apply_and_repeat_keep_first_success_history(self):
        product, template = self._product("IMG-EXACT")
        original_image = template.image_1920
        batch = self._batch()
        line = self._file(batch, "IMG-EXACT.png")
        self._scan(batch)
        self.assertEqual(line.state, "ready")
        self.assertEqual(line.product_id, product)
        self.assertEqual(line.before_image, original_image)
        self.assertEqual(batch.file_count, 1)
        self._apply(batch)
        self.assertEqual(line.state, "updated")
        self.assertEqual(line.before_image, original_image)
        self.assertNotEqual(template.image_1920, original_image)
        self.assertTrue(template.is_published)
        self.assertEqual(template.website_image_source_checksum, line.source_checksum)
        self.assertEqual(len(line.attempt_ids), 2)
        with self.assertRaises(UserError):
            batch.action_scan()
        self.assertEqual(batch.applied_count, 1)
        self.assertEqual(line.attempt_ids.filtered(lambda attempt: attempt.operation == "apply").state, "updated")

    def test_matching_existing_image_is_unchanged_with_before_snapshot(self):
        product, template = self._product("IMG-UNCHANGED")
        first = self._batch("First upload")
        applied = self._file(first, "IMG-UNCHANGED.png")
        self._scan(first)
        self._apply(first)
        current_image = template.image_1920

        second = self._batch("Repeated upload")
        repeated = self._file(second, "IMG-UNCHANGED.png", payload=base64.b64decode(applied.image))
        self._scan(second)
        self.assertEqual(repeated.before_image, current_image)
        self._apply(second)
        self.assertEqual(repeated.state, "unchanged")
        self.assertEqual(repeated.before_image, current_image)
        self.assertEqual(template.image_1920, current_image)

    def test_published_image_opens_its_existing_product_page(self):
        product, template = self._product("IMG-PRODUCT-PAGE")
        batch = self._batch()
        line = self._file(batch, "IMG-PRODUCT-PAGE.png")
        with self.assertRaises(UserError):
            line.action_open_product_page()
        self._scan(batch)
        self._apply(batch)
        action = line.action_open_product_page()
        self.assertEqual(action, {"type": "ir.actions.act_url", "url": template.website_url, "target": "new"})
        self.assertEqual(line.state, "updated")
        self.assertEqual(line.template_id, template)
        with self.assertRaises(AccessError):
            line.with_user(self.ordinary).action_open_product_page()

    def test_product_page_button_is_translated_in_arabic_view(self):
        self.env["res.lang"]._activate_lang("ar_001")
        view = self.env["ab_storefront_image_batch"].with_user(self.admin).with_context(lang="ar_001").get_view(
            view_id=self.env.ref("ab_ecommerce_storefront.image_batch_form").id,
            view_type="form",
        )
        self.assertIn('string="عرض صفحة المنتج"', view["arch"])
        self.assertIn("ستنتهي المجموعة الحالية", view["arch"])

    def test_copy_name_requires_explicit_confirmation(self):
        product, template = self._product("113175")
        original = template.image_1920
        batch = self._batch()
        line = self._file(batch, "Photos/113175 - Copy.jpg")
        self._scan(batch)
        self.assertEqual(line.state, "needs_match")
        self.assertEqual(line.match_code, "113175")
        self.external.assert_not_called()
        self.assertEqual(template.image_1920, original)
        with patch.object(type(batch), "_queue"):
            line.action_confirm_match()
            batch._process_files(batch.generation, "scanning")
        self.assertEqual(line.product_id, product)
        self.assertEqual(line.state, "ready")
        self._apply(batch)
        self.assertEqual(line.state, "updated")

    def test_duplicate_files_have_separate_rows_and_explicit_choice(self):
        self._product("IMG-CHOICE")
        batch = self._batch()
        first = self._file(batch, "IMG-CHOICE.jpg")
        second = self._file(batch, "IMG-CHOICE.jpeg", "green")
        self._scan(batch)
        self.assertEqual(set(batch.line_ids.mapped("state")), {"choose"})
        self.assertEqual(batch.file_count, 2)
        self.assertEqual(batch.review_count, 2)
        self.assertEqual(len(first.candidate_ids), 2)
        second.action_choose_image()
        self.assertEqual(first.state, "ignored")
        self.assertEqual(second.state, "ready")
        self._apply(batch)
        self.assertEqual(batch.applied_count, 1)
        self.assertEqual(batch.ignored_count, 1)
        self.assertEqual(batch.state, "done")

    def test_source_file_invalid_does_not_touch_product(self):
        _, template = self._product("IMG-INVALID")
        original = template.image_1920
        batch = self._batch()
        line = self._file(batch, "IMG-INVALID.png", payload=b"not an image")
        self._scan(batch)
        self.assertEqual(line.state, "invalid")
        self.assertEqual(template.image_1920, original)
        self.assertTrue(template.is_published)

    def test_connection_failure_is_recoverable_without_exposing_details(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        self.external.side_effect = RuntimeError("private external connection details")
        self._scan(batch)
        self.assertEqual(line.state, "connection_error")
        self.assertNotIn("private", line.reason)
        self.external.side_effect = None
        self.external.return_value = {}
        with patch.object(type(batch), "_queue"):
            line.action_retry()
            batch._process_files(batch.generation, "scanning")
        self.assertEqual(line.state, "needs_match")
        self.assertEqual(len(line.attempt_ids), 2)

    def test_changed_current_image_is_not_overwritten(self):
        _, template = self._product("IMG-CHANGED")
        batch = self._batch()
        line = self._file(batch, "IMG-CHANGED.png")
        self._scan(batch)
        template.write({"image_1920": base64.b64encode(self._payload("green"))})
        newer = template.image_1920
        self._apply(batch)
        self.assertEqual(line.state, "changed")
        self.assertEqual(template.image_1920, newer)
        self.assertTrue(template.is_published)
        self.assertEqual(batch.state, "partial")

    @mute_logger("odoo.addons.ab_website_sale_product.models.product_image_sync")
    def test_application_failure_rolls_back_image_and_publication(self):
        _, template = self._product("IMG-FAIL", published=False)
        batch = self._batch()
        line = self._file(batch, "IMG-FAIL.png")
        self._scan(batch)
        original = template.image_1920

        def fail_after_write(record, payload, source_checksum=None):
            record.write({"image_1920": payload, "is_published": True})
            raise UserError("Simulated failed image processing")

        with patch.object(type(template), "_apply_website_sync_image", fail_after_write):
            self._apply(batch)
        self.assertEqual(line.state, "error")
        self.assertEqual(template.image_1920, original)
        self.assertFalse(template.is_published)

    def test_retry_selection_preserves_completed_files_and_attempts(self):
        self._product("IMG-DONE")
        batch = self._batch()
        done = self._file(batch, "IMG-DONE.png")
        retry = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        self._apply(batch)
        before = done.attempt_ids.ids
        with patch.object(type(batch), "_queue"):
            retry.action_retry_selected()
            batch._process_files(batch.generation, "scanning")
        self.assertEqual(done.state, "updated")
        self.assertEqual(done.attempt_ids.ids, before)
        self.assertEqual(len(retry.attempt_ids), 2)

    def test_paused_generation_cannot_process_old_queued_work(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        with patch.object(type(batch), "_queue"):
            batch.action_scan()
            generation = batch.generation
            batch.action_pause()
            batch._process_files(generation, "scanning")
            self.assertEqual(line.state, "pending_scan")
            batch.action_resume()
            batch._process_files(batch.generation, "scanning")
        self.assertEqual(line.state, "needs_match")

    def test_pause_request_does_not_lock_processing_batch(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        with patch.object(type(batch), "_queue"):
            batch.action_scan()
        generation = batch.generation
        with patch.object(type(batch), "try_lock_for_update", side_effect=AssertionError("Pause locked the batch")):
            batch.action_pause()
            batch.action_pause()
        self.assertEqual(batch.phase, "scanning")
        self.assertTrue(batch.pause_requested)
        self.assertEqual(len(batch.event_ids.filtered(lambda event: event.kind == "pause_requested")), 1)
        self.assertEqual(batch.event_ids.filtered(lambda event: event.kind == "pause_requested").generation, generation)
        batch._process_files(generation, "scanning")
        self.assertEqual(batch.phase, "paused")
        self.assertFalse(batch.pause_requested)
        self.assertEqual(line.state, "pending_scan")

    def test_ordinary_public_and_portal_users_cannot_read_or_call_actions(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        for user in (self.ordinary, self.env.ref("base.public_user")):
            with self.assertRaises(AccessError):
                batch.with_user(user).read(["name"])
            with self.assertRaises(AccessError):
                line.with_user(user).action_retry()
            with self.assertRaises(AccessError):
                batch.with_user(user).action_apply_selected()
            with self.assertRaises(AccessError):
                batch.with_user(user).action_resume()
            with self.assertRaises(AccessError):
                line.attempt_ids.with_user(user).read(["state"])

    def test_admin_cannot_forge_results_or_modify_history(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        with self.assertRaises(AccessError):
            line.write({"state": "updated"})
        with self.assertRaises(AccessError):
            batch.write({"company_id": self.other_company.id})
        with self.assertRaises(AccessError):
            line.attempt_ids.with_user(self.admin).write({"state": "updated"})
        with self.assertRaises(AccessError):
            self.Batch.create({"name": "Forged", "website_id": self.website.id})

    def test_other_company_records_and_direct_methods_are_isolated(self):
        other_batch = _internal(self.Batch.with_context(allowed_company_ids=self.other_company.ids)).create({
            "name": "Other", "company_id": self.other_company.id, "website_id": self.other_website.id, "phase": "review"})
        other_line = self._file(other_batch, "UNKNOWN.png")
        for record in (other_batch.with_context(allowed_company_ids=self.company.ids),
                       other_line.with_context(allowed_company_ids=self.company.ids)):
            with self.assertRaises(AccessError):
                record.read(["name"])
        with self.assertRaises(AccessError):
            other_batch.with_context(allowed_company_ids=self.company.ids).action_scan()

    def test_unselected_files_are_not_applied(self):
        _, template = self._product("IMG-UNSELECTED")
        batch = self._batch()
        line = self._file(batch, "IMG-UNSELECTED.png")
        self._scan(batch)
        line.selected = False
        with self.assertRaises(UserError):
            batch.action_apply_selected()
        self.assertFalse(template.website_image_source_checksum)

    def test_review_download_is_bound_to_batch(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        action = batch.action_download_review_list()
        attachment_id = int(action["url"].split("/")[-1].split("?")[0])
        attachment = self.env["ir.attachment"].browse(attachment_id)
        self.assertEqual(attachment.res_model, batch._name)
        self.assertEqual(attachment.res_id, batch.id)
        self.assertIn(line.name, base64.b64decode(attachment.datas).decode())

    def test_batch_grid_can_save_only_its_own_review_choices(self):
        self._product("IMG-GRID")
        batch = self._batch()
        line = self._file(batch, "IMG-GRID.png")
        self._scan(batch)
        batch.write({"line_ids": [Command.update(line.id, {"selected": False})]})
        self.assertFalse(line.selected)
        other = self._file(self._batch("Other"), "OTHER.png")
        with self.assertRaises(AccessError):
            batch.write({"line_ids": [Command.update(other.id, {"selected": True})]})
        with self.assertRaises(AccessError):
            batch.write({"line_ids": [Command.update(line.id, {"state": "updated"})]})

    def test_paused_application_cannot_be_replaced_by_scan_or_retry(self):
        self._product("IMG-PAUSE")
        batch = self._batch()
        ready = self._file(batch, "IMG-PAUSE.png")
        error = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        with patch.object(type(batch), "_queue"):
            batch.action_apply_selected()
            batch.action_pause()
            batch._process_files(batch.generation, "applying")
            with self.assertRaises(UserError):
                batch.action_scan()
            with self.assertRaises(UserError):
                error.action_retry()
            self.assertEqual(ready.state, "queued")
            batch.action_resume()
            batch._process_files(batch.generation, "applying")
        self.assertEqual(ready.state, "updated")

    def test_new_catalog_product_keeps_company_website_and_preview_link(self):
        self.env["ab_product"].sudo().with_context(install_mode=True).create({"product_card_name": "IMG-NEW", "code": "IMG-NEW",
            "default_price": 25, "website_sale_available": True})
        batch = self._batch()
        line = self._file(batch, "IMG-NEW.png")
        self._scan(batch)
        self.assertFalse(line.template_id)
        self._apply(batch)
        self.assertEqual(line.state, "updated")
        self.assertTrue(line.template_id)
        self.assertEqual(line.template_id.company_id, batch.company_id)
        self.assertEqual(line.template_id.website_id, batch.website_id)
        self.assertTrue(line.current_image)

    def test_fallback_product_is_created_only_after_application_and_is_scoped(self):
        self.external.return_value = {"IMG-FALLBACK": [{"item_id": 987654321, "name": "Fallback Image", "price": 25}]}
        batch = self._batch()
        line = self._file(batch, "IMG-FALLBACK.png")
        self._scan(batch)
        self.assertEqual(line.state, "ready")
        self.assertFalse(line.template_id)
        self._apply(batch)
        self.assertEqual(line.state, "updated")
        self.assertEqual(line.template_id.company_id, batch.company_id)
        self.assertEqual(line.template_id.website_id, batch.website_id)
        self.assertTrue(line.template_id.is_published)

    def test_connection_outage_is_looked_up_once_per_checkpoint(self):
        batch = self._batch()
        self._file(batch, "UNKNOWN1.png")
        self._file(batch, "UNKNOWN2.png")
        self.external.side_effect = RuntimeError("offline")
        self._scan(batch)
        self.assertEqual(set(batch.line_ids.mapped("state")), {"connection_error"})
        self.assertEqual(self.external.call_count, 1)

    def test_product_lock_contention_preserves_pending_work_for_queue_retry(self):
        self._product("IMG-LOCK")
        batch = self._batch()
        line = self._file(batch, "IMG-LOCK.png")
        self._scan(batch)
        with patch.object(type(batch), "_queue"):
            batch.action_apply_selected()
            with patch.object(type(line.template_id), "try_lock_for_update", return_value=self.env["product.template"]):
                with self.assertRaises(RetryableJobError):
                    batch._process_files(batch.generation, "applying")
        self.assertEqual(line.state, "queued")

    def test_activity_snapshots_survive_subsequent_retry(self):
        batch = self._batch()
        line = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        event = batch.event_ids.filtered(lambda event: event.kind == "scan_completed")
        self.assertEqual(event.review, 1)
        self.assertEqual(event.received, 1)
        with patch.object(type(batch), "_queue"):
            line.action_retry()
            batch._process_files(batch.generation, "scanning")
        self.assertEqual(len(batch.event_ids.filtered(lambda event: event.kind == "scan_completed")), 2)
        self.assertTrue(event.exists())
        with self.assertRaises(AccessError):
            event.with_user(self.admin).write({"applied": 100})

    def test_background_task_is_bounded_and_keeps_the_requesting_user(self):
        batch = self._batch()
        self._file(batch, "UNKNOWN.png")
        batch.action_scan()
        job = self.env["queue.job"].sudo().search([("uuid", "=", batch.job_uuid)])
        self.assertEqual(job.user_id, self.admin)
        self.assertEqual(job.max_retries, 3)
        self.assertEqual(job.channel, "root.storefront_images")
        self.assertEqual(batch.state, "scanning")
        with self.assertRaises(UserError):
            batch.action_resume()

    def test_stopped_worker_is_reported_and_remaining_files_can_resume(self):
        self._product("IMG-RECOVER")
        batch = self._batch()
        ready = self._file(batch, "IMG-RECOVER.png")
        review = self._file(batch, "UNKNOWN.png")
        self._scan(batch)
        batch.action_apply_selected()
        old_uuid = batch.job_uuid
        job = Job.load(batch.env, old_uuid)
        job.set_started()
        job.store()
        batch.invalidate_recordset()
        self.assertEqual(batch.state, "applying")
        with self.assertRaises(UserError):
            batch.action_resume()

        job.worker_pid = 999999999
        job.store()
        batch.invalidate_recordset()
        self.assertEqual(batch.state, "interrupted")
        message = batch.with_context(lang="en_US").interruption_message
        self.assertIn("0 of 2", message)
        self.assertIn("1 are waiting to apply", message)
        self.assertIn("1 need review", message)
        batch.action_resume()
        self.assertNotEqual(batch.job_uuid, old_uuid)
        old_job_sudo = self.env["queue.job"].sudo().search([("uuid", "=", old_uuid)])
        self.assertEqual(old_job_sudo.state, "cancelled")
        self.assertEqual(ready.state, "queued")
        batch._process_files(batch.generation, "applying")
        self.assertEqual(ready.state, "updated")
        self.assertEqual(review.state, "needs_match")

    def _failed_scan(self):
        batch = self._batch("Stopped image batch")
        self._file(batch, "UNKNOWN.png")
        batch.action_scan()
        job = Job.load(batch.env, batch.job_uuid)
        job.set_failed(exc_message="Worker stopped")
        job.store()
        batch.invalidate_recordset()
        return batch, job.db_record()

    def test_cancel_failed_task_preserves_files_and_returns_dialog(self):
        batch, job = self._failed_scan()
        generation = batch.generation
        states = batch.line_ids.mapped("state")
        payloads = batch.line_ids.mapped("image")
        action = batch.with_context(ab_image_sync_dialog=True).action_cancel_stopped_task()
        self.assertEqual(job.state, "cancelled")
        self.assertEqual(batch.phase, "paused")
        self.assertEqual(batch.generation, generation + 1)
        self.assertEqual(batch.resume_phase, "scanning")
        self.assertEqual(batch.line_ids.mapped("state"), states)
        self.assertEqual(batch.line_ids.mapped("image"), payloads)
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["res_id"], batch.id)
        self.assertEqual(batch.event_ids.filtered(lambda event: event.kind == "task_cancelled").actor_id, self.admin)
        batch.action_resume()
        self.assertNotEqual(batch.job_uuid, job.uuid)
        self.assertEqual(batch.line_ids.state, "pending_scan")

    def test_cancel_rejects_live_and_waiting_tasks(self):
        batch = self._batch()
        self._file(batch, "UNKNOWN.png")
        batch.action_scan()
        with self.assertRaises(UserError):
            batch.action_cancel_stopped_task()
        job = Job.load(batch.env, batch.job_uuid)
        job.set_started()
        job.store()
        with self.assertRaises(UserError):
            batch.action_cancel_stopped_task()
        self.assertEqual(job.db_record().state, "started")

    def test_cancel_dead_worker_releases_only_its_task(self):
        batch = self._batch()
        self._file(batch, "UNKNOWN.png")
        batch.action_scan()
        job = Job.load(batch.env, batch.job_uuid)
        job.set_started()
        job.worker_pid = 999999999
        job.store()
        batch.action_cancel_stopped_task()
        self.assertEqual(job.db_record().state, "cancelled")
        self.assertEqual(batch.phase, "paused")

    def test_cancel_requires_admin_and_allowed_company(self):
        batch, job = self._failed_scan()
        with self.assertRaises(AccessError):
            batch.with_user(self.ordinary).action_cancel_stopped_task()
        with self.assertRaises(AccessError):
            batch.with_context(allowed_company_ids=self.other_company.ids).action_cancel_stopped_task()
        self.assertEqual(job.state, "failed")

    def test_cancel_rejects_another_batch_task(self):
        batch, job = self._failed_scan()
        other, other_job = self._failed_scan()
        _internal(batch).write({"job_uuid": other_job.uuid})
        with self.assertRaises(AccessError):
            batch.action_cancel_stopped_task()
        self.assertEqual(job.state, "failed")
        self.assertEqual(other_job.state, "failed")

    def test_cancel_invalidates_stale_work_and_keeps_applied_files(self):
        batch, job = self._failed_scan()
        saved = self._file(batch, "APPLIED.png")
        _internal(saved).write({"state": "updated"})
        generation = batch.generation
        batch.action_cancel_stopped_task()
        batch._process_files(generation, "scanning")
        self.assertEqual(saved.state, "updated")
        self.assertEqual(batch.line_ids.filtered(lambda line: line != saved).state, "pending_scan")

    def test_dialog_history_includes_older_batches(self):
        action = self.Batch.with_context(ab_image_sync_dialog=True).action_open_image_batches()
        self.assertEqual(action["target"], "new")
        self.assertFalse(action["context"]["search_default_today"])

    def test_replayed_upload_completion_does_not_reset_processing(self):
        wizard = self.env["ab.website.sale.add.many.by.codes.wizard"].with_user(self.admin).create({"source_mode": "folder"})
        self.addCleanup(wizard.unlink)
        wizard._start_image_upload("folder", "Replay")
        raw = self._payload()
        wizard._save_image_file(io.BytesIO(raw), "UNKNOWN.png", len(raw))
        wizard._finish_image_upload()
        batch = wizard.image_batch_id
        with patch.object(type(batch), "_queue"):
            batch.action_scan()
            before = batch.generation
            wizard._finish_image_upload()
        self.assertEqual(batch.phase, "scanning")
        self.assertEqual(batch.generation, before)
        self.assertEqual(len(batch.event_ids.filtered(lambda event: event.kind == "upload_completed")), 1)

    def test_incomplete_scan_cannot_apply_partially_reviewed_files(self):
        self._product("IMG-PARTIAL-SCAN")
        batch = self._batch()
        ready = self._file(batch, "IMG-PARTIAL-SCAN.png")
        self._file(batch, "UNKNOWN.png")
        ready._scan()
        self.assertEqual(ready.state, "ready")
        with self.assertRaises(UserError):
            batch.action_apply_selected()
        self.assertEqual(ready.state, "ready")

    def test_activity_uses_event_time_instead_of_transaction_start(self):
        batch = self._batch()
        first_time = datetime(2026, 11, 26, 13, 28, 0)
        with patch.object(fields.Datetime, "now", return_value=first_time):
            batch._log_event("applying")
        with patch.object(fields.Datetime, "now", return_value=first_time + timedelta(minutes=10)):
            batch._log_event("apply_completed")
        started = batch.event_ids.filtered(lambda event: event.kind == "applying")
        completed = batch.event_ids.filtered(lambda event: event.kind == "apply_completed")
        self.assertEqual(completed.occurred_at - started.occurred_at, timedelta(minutes=10))
        self.assertEqual(completed.create_date, started.create_date)
