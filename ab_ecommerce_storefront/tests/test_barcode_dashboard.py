from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user

from . import test_barcode_update as barcode_tests
from ..models.barcode_update import BarcodeSourceError


@tagged("post_install", "-at_install")
class TestStorefrontBarcodeDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("ir_attachment.location", "db")
        cls.manager = new_test_user(cls.env, login="barcode_dashboard_manager",
            groups="base.group_user,stock.group_stock_manager,product.group_product_manager")
        cls.other = new_test_user(cls.env, login="barcode_dashboard_other",
            groups="base.group_user,stock.group_stock_manager,product.group_product_manager")
        cls.reader = new_test_user(cls.env, login="barcode_dashboard_reader", groups="base.group_user")
        cls.website = cls.env["website"].search([("company_id", "=", cls.env.company.id)], limit=1)
        cls.other_company = cls.env["res.company"].create({"name": "Barcode Dashboard Other Company"})
        cls.other_website = cls.env["website"].create({"name": "Barcode Other Website", "company_id": cls.other_company.id})

    def setUp(self):
        super().setUp()
        self.Run = self.env["ab_storefront_barcode_run"].with_user(self.manager)
        self.queue_patcher = patch.object(type(self.Run), "_enqueue")
        self.enqueue = self.queue_patcher.start()
        self.addCleanup(patch.stopall)

    def _product(self, code, **kwargs):
        return barcode_tests.TestStorefrontBarcodeUpdate._product(
            self, code, source="SOURCE-" + code, current="OLD-" + code, **kwargs,
        )

    def _start(self, templates=None, source="replica", batch_size=2):
        if templates is None:
            run_id = self.Run.start_check(website_id=self.website.id, source=source, batch_size=batch_size)
        else:
            run_id = self.Run.start_check(scope="selected", template_ids=templates.ids, source=source, batch_size=batch_size)
        return self.Run.browse(run_id)

    def _drain(self, run):
        for count in range(30):
            if run.state not in ("queued", "running"):
                return
            run._process_checkpoint()
        self.fail("Barcode check did not finish its bounded checkpoints")

    def test_scans_entire_scope_in_batches_and_applies_only_after_approval(self):
        products = [self._product("DASH-" + str(index)) for index in range(3)]
        run = self._start()
        self._drain(run)
        self.assertEqual(run.state, "review")
        self.assertEqual(run.checked_count, 3)
        self.assertEqual(run.ready_count, 3)
        for product, template in products:
            self.assertEqual(template.barcode, "OLD-" + product.code)
        self.assertEqual(len(run.item_ids.preview_line_id.update_id), 2)
        run.action_apply_ready()
        self._drain(run)
        self.assertEqual(run.state, "done")
        self.assertEqual(run.applied_count, 3)
        self.assertEqual(run.applied_by, self.manager)
        for product, template in products:
            self.assertEqual(template.barcode, product.barcode_ids.name)

    def test_new_check_rechecks_old_products_and_includes_new_products(self):
        self._product("DASH-RECHECK-1")
        run = self._start()
        self._drain(run)
        run.action_apply_ready()
        self._drain(run)
        self._product("DASH-RECHECK-2")
        repeated = self._start()
        self._drain(repeated)
        self.assertNotEqual(run, repeated)
        self.assertEqual(repeated.total_count, 2)
        self.assertEqual(repeated.checked_count, 2)
        self.assertEqual(repeated.unchanged_count, 1)
        self.assertEqual(repeated.ready_count, 1)

    def test_snapshot_excludes_products_created_after_start(self):
        first, template = self._product("DASH-SNAPSHOT-1")
        run = self._start()
        self._product("DASH-SNAPSHOT-2")
        self._drain(run)
        self.assertEqual(run.item_ids.template_id, template)
        self.assertEqual(run.total_count, 1)

    def test_pause_stop_and_resume_preserve_progress_and_membership(self):
        products = [self._product("DASH-PAUSE-" + str(index)) for index in range(3)]
        run = self._start(batch_size=1)
        run._process_checkpoint()
        run._process_checkpoint()
        run._process_checkpoint()
        self.assertEqual(run.checked_count, 1)
        run.action_pause()
        run._process_checkpoint()
        self.assertEqual(run.checked_count, 1)
        self.assertEqual(run.state, "paused")
        run.action_stop()
        self.assertEqual(run.state, "stopped")
        run.action_resume()
        self._drain(run)
        self.assertEqual(run.checked_count, 3)
        self.assertEqual(len(run.item_ids), 3)
        self.assertEqual(run.state, "review")

    def test_another_active_check_blocks_start_and_resume(self):
        self._product("DASH-ACTIVE")
        first = self._start()
        with self.assertRaises(UserError):
            self._start()
        first.action_stop()
        second = self._start()
        with self.assertRaises(UserError):
            first.action_resume()
        self.assertEqual(second.state, "queued")

    def test_source_change_after_scan_prevents_stale_apply(self):
        product, template = self._product("DASH-STALE")
        run = self._start(template)
        self._drain(run)
        product.barcode_ids.name = "CHANGED-AFTER-SCAN"
        run.action_apply_ready()
        self._drain(run)
        self.assertEqual(run.applied_count, 0)
        self.assertEqual(run.conflict_count, 1)
        self.assertEqual(template.barcode, "OLD-DASH-STALE")

    def test_duplicate_source_is_reported_and_never_applied(self):
        first, first_template = self._product("DASH-DUPLICATE-1")
        second, second_template = self._product("DASH-DUPLICATE-2")
        second.barcode_ids = first.barcode_ids
        run = self._start(first_template | second_template)
        self._drain(run)
        self.assertEqual(run.conflict_count, 2)
        self.assertEqual(run.ready_count, 0)
        with self.assertRaises(UserError):
            run.action_apply_ready()

    def test_confirm_empty_source_before_applying_clear(self):
        product, template = self._product("DASH-CLEAR")
        product.barcode_ids = False
        run = self._start(template)
        self._drain(run)
        self.assertEqual(run.ready_count, 1)
        with self.assertRaises(UserError):
            run.action_apply_ready()
        run.action_apply_ready(allow_clear=True)
        self._drain(run)
        self.assertFalse(template.barcode)

    def test_source_outage_stops_safely_and_can_resume(self):
        product, template = self._product("DASH-OFFLINE")
        run = self._start(template, source="eplus")
        update_type = type(self.env["ab_storefront_barcode_update"])
        with patch.object(update_type, "_source_values", side_effect=BarcodeSourceError("offline")):
            self._drain(run)
        self.assertEqual(run.state, "failed")
        self.assertEqual(template.barcode, "OLD-DASH-OFFLINE")
        values = {product.id: {"code": product.code, "serial": product.eplus_serial, "barcodes": ["RECOVERED-BARCODE"]}}
        with patch.object(update_type, "_source_values", return_value=values):
            run.action_resume()
            self._drain(run)
        self.assertEqual(run.state, "review")
        self.assertEqual(run.ready_count, 1)
        self.assertEqual(template.barcode, "OLD-DASH-OFFLINE")

    def test_readonly_target_does_not_block_remaining_products(self):
        first, restricted = self._product("DASH-RULE-1")
        second, allowed = self._product("DASH-RULE-2")
        self.env["ir.rule"].create({
            "name": "Barcode scan denied write", "model_id": self.env["ir.model"]._get_id("product.template"),
            "domain_force": repr([("id", "!=", restricted.id)]), "perm_read": False, "perm_write": True,
            "perm_create": False, "perm_unlink": False,
        })
        run = self._start()
        self._drain(run)
        self.assertEqual(run.failed_count, 1)
        self.assertEqual(run.ready_count, 1)
        self.assertEqual(run.checked_count, 2)

    def test_rpc_denies_unprivileged_forged_progress_and_other_operators(self):
        product, template = self._product("DASH-ACCESS")
        with self.assertRaises(AccessError):
            self.Run.with_user(self.reader).dashboard()
        with self.assertRaises(AccessError):
            self.Run.with_user(self.reader).start_check(website_id=self.website.id)
        run = self._start(template)
        with self.assertRaises(AccessError):
            run.write({"state": "review", "ready_count": 100})
        with self.assertRaises(AccessError):
            run.with_user(self.other).action_stop()
        with self.assertRaises(AccessError):
            run.with_user(self.other).get_status()
        with self.assertRaises(AccessError):
            self.Run.create({"name": "Forged run", "scope": "all", "source": "replica"})
        with self.assertRaises(AccessError):
            run.unlink()

    def test_company_scope_and_run_results_are_isolated(self):
        product, template = self._product("DASH-COMPANY")
        other, foreign_template = self._product("DASH-FOREIGN", company_id=self.other_company.id)
        with self.assertRaises(AccessError):
            self.Run.start_check(website_id=self.other_website.id)
        with self.assertRaises(AccessError):
            self._start(foreign_template)
        run = self._start()
        self._drain(run)
        self.assertEqual(run.item_ids.template_id, template)
        self.manager.sudo().company_ids |= self.other_company
        with self.assertRaises(AccessError):
            run.with_context(allowed_company_ids=self.other_company.ids).get_status()

    def test_readonly_inventory_role_cannot_start_product_updates(self):
        self._product("DASH-ACL")
        readonly = new_test_user(self.env, login="barcode_dashboard_readonly", groups="base.group_user,stock.group_stock_manager")
        with self.assertRaises(AccessError):
            self.Run.with_user(readonly).start_check(website_id=self.website.id)

    def test_dashboard_and_history_use_the_saved_run(self):
        product, template = self._product("DASH-HISTORY")
        run = self._start(template)
        self._drain(run)
        data = self.Run.dashboard(run_id=run.id, scope="selected", template_ids=template.ids)
        self.assertEqual(data["run"]["checked"], 1)
        self.assertEqual(data["run"]["ready"], 1)
        self.assertEqual(run.action_open_progress()["params"]["run_id"], run.id)
        self.assertEqual(template.with_user(self.manager).action_open_barcode_update()["tag"], "ab_ecommerce_storefront.barcode_dashboard")

    def test_background_job_keeps_the_operator_and_company(self):
        product, template = self._product("DASH-QUEUE")
        self.queue_patcher.stop()
        run = self._start(template)
        job = self.env["queue.job"].search([("identity_key", "=", f"barcode-check-{run.id}-0")])
        self.assertEqual(len(job), 1)
        self.assertEqual(job.user_id, self.manager)
        self.assertEqual(job.company_id, run.company_id)
        self.assertEqual(job.model_name, "ab_storefront_barcode_run")
