from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestStorefrontBarcodeUpdate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("ir_attachment.location", "db")
        cls.manager = new_test_user(
            cls.env, login="barcode_inventory_manager",
            groups="base.group_user,stock.group_stock_manager,product.group_product_manager",
        )
        cls.other_manager = new_test_user(
            cls.env, login="barcode_other_manager",
            groups="base.group_user,stock.group_stock_manager,product.group_product_manager",
        )
        cls.reader = new_test_user(
            cls.env, login="barcode_product_editor", groups="base.group_user,product.group_product_manager",
        )
        cls.other_company = cls.env["res.company"].create({"name": "Barcode Other Company"})

    def _product(self, code, source="SOURCE-001", current="OLD-001", **values):
        product = self.env["ab_product"].with_context(install_mode=True).create({
            "product_card_name": code, "code": code, "eplus_serial": 120001,
            "default_price": 25, "website_sale_available": True,
        })
        if source:
            product.barcode_ids = self.env["ab_product_barcode"].create({"name": source})
        template = self.env["product.template"].create({
            "name": code, "ab_product_id": product.id, "list_price": 25,
            "company_id": self.env.company.id, "barcode": current, **values,
        })
        return product, template

    def _update(self, templates, source="replica", user=None):
        return self.env["ab_storefront_barcode_update"].with_user(user or self.manager).create({
            "template_ids": [Command.set(templates.ids)], "source": source,
        })

    def _source(self, product, barcode):
        return {product.id: {"code": product.code, "serial": product.eplus_serial,
                             "barcodes": [barcode] if barcode else []}}

    def test_replica_preview_and_apply_records_audit_without_master_edits(self):
        product, template = self._product("BAR-REPLICA")
        update = self._update(template)
        update.action_preview()
        self.assertEqual(template.barcode, "OLD-001")
        self.assertEqual(update.line_ids.new_barcode, "SOURCE-001")
        update.action_apply()
        self.assertEqual(template.barcode, "SOURCE-001")
        self.assertEqual(product.barcode_ids.name, "SOURCE-001")
        self.assertEqual(update.applied_by, self.manager)
        self.assertTrue(update.applied_at)
        self.assertFalse(template.ab_barcode_verified)
        self.assertEqual(update.line_ids.old_barcode, "OLD-001")

    def test_duplicate_master_barcode_is_blocked(self):
        product, template = self._product("BAR-DUPLICATE")
        other, other_template = self._product("BAR-DUPLICATE-OTHER", source=False, current="OLD-002")
        other.barcode_ids = product.barcode_ids
        update = self._update(template | other_template)
        update.action_preview()
        self.assertTrue(update.has_conflicts)
        with self.assertRaises(UserError):
            update.action_apply()
        self.assertEqual(template.barcode, "OLD-001")
        self.assertEqual(other_template.barcode, "OLD-002")

    def test_multiple_source_barcodes_require_source_review(self):
        product, template = self._product("BAR-MULTIPLE")
        product.barcode_ids |= self.env["ab_product_barcode"].create({"name": "SECOND-SOURCE"})
        update = self._update(template)
        update.action_preview()
        self.assertTrue(update.has_conflicts)
        with self.assertRaises(UserError):
            update.action_apply()

    def test_conflicting_archived_product_is_detected(self):
        product, template = self._product("BAR-ARCHIVED-CONFLICT")
        other = self.env["product.template"].create({"name": "Archived barcode owner", "barcode": "SOURCE-001"})
        other.active = False
        update = self._update(template)
        update.action_preview()
        self.assertTrue(update.has_conflicts)
        with self.assertRaises(UserError):
            update.action_apply()

    def test_packaging_conflict_is_detected(self):
        product, template = self._product("BAR-PACKAGING")
        self.env["product.uom"].create({
            "product_id": template.product_variant_id.id, "uom_id": template.uom_id.id, "barcode": "SOURCE-001",
        })
        update = self._update(template)
        update.action_preview()
        self.assertTrue(update.has_conflicts)

    def test_barcode_swap_is_atomic(self):
        first, first_template = self._product("BAR-SWAP-1", source="SWAP-B", current="SWAP-A")
        second, second_template = self._product("BAR-SWAP-2", source="SWAP-A", current="SWAP-B")
        update = self._update(first_template | second_template)
        update.action_preview()
        self.assertFalse(update.has_conflicts)
        update.action_apply()
        self.assertEqual(first_template.barcode, "SWAP-B")
        self.assertEqual(second_template.barcode, "SWAP-A")

    def test_eplus_correction_survives_later_website_sync_preparation(self):
        product, template = self._product("BAR-EPLUS")
        update = self._update(template, source="eplus")
        with patch.object(type(update), "_source_values", return_value=self._source(product, "EPLUS-CORRECT")):
            update.action_preview()
            update.action_apply()
        self.assertEqual(template.barcode, "EPLUS-CORRECT")
        self.assertTrue(template.ab_barcode_verified)
        self.assertEqual(product.barcode_ids.name, "SOURCE-001")
        self.assertEqual(product._prepare_website_product_variant_vals()["barcode"], "EPLUS-CORRECT")
        self.env["ab_product_classification_taxonomy"].action_prepare()
        product._sync_website_products()
        self.assertEqual(template.barcode, "EPLUS-CORRECT")

    def test_eplus_resolves_existing_duplicate_website_barcodes(self):
        first, first_template = self._product("BAR-EXISTING-DUP-1", source="DUP-OLD", current="DUP-OLD")
        with patch.object(type(self.env["product.product"]), "_check_duplicated_product_barcodes", return_value=None):
            second, second_template = self._product("BAR-EXISTING-DUP-2", source=False, current="DUP-OLD")
        second.with_context(install_mode=True).eplus_serial = 120002
        second.barcode_ids = first.barcode_ids
        update = self._update(first_template | second_template, source="eplus")
        values = {**self._source(first, "DUP-OLD"), **self._source(second, "CORRECT-SECOND")}
        with patch.object(type(update), "_source_values", return_value=values):
            update.action_preview()
            self.assertFalse(update.has_conflicts)
            update.action_apply()
        self.assertEqual(first_template.barcode, "DUP-OLD")
        self.assertEqual(second_template.barcode, "CORRECT-SECOND")
        self.assertEqual(second._prepare_website_product_variant_vals()["barcode"], "CORRECT-SECOND")

    def test_failed_second_write_rolls_back_all_barcode_changes(self):
        first, first_template = self._product("BAR-ROLLBACK-1", source="NEW-FIRST", current="OLD-FIRST")
        second, second_template = self._product("BAR-ROLLBACK-2", source="NEW-SECOND", current="OLD-SECOND")
        update = self._update(first_template | second_template)
        update.action_preview()
        original_write = type(self.env["product.product"]).write

        def write(records, values):
            if values.get("barcode") == "NEW-SECOND":
                raise UserError("Second write failed")
            return original_write(records, values)

        with patch.object(type(self.env["product.product"]), "write", write):
            with self.assertRaises(UserError):
                update.action_apply()
        self.assertEqual(first_template.barcode, "OLD-FIRST")
        self.assertEqual(second_template.barcode, "OLD-SECOND")
        self.assertEqual(update.state, "preview")
        self.assertFalse(update.applied_at)

    def test_replica_update_releases_eplus_approval(self):
        product, template = self._product("BAR-RELEASE")
        update = self._update(template, source="eplus")
        with patch.object(type(update), "_source_values", return_value=self._source(product, "EPLUS-CORRECT")):
            update.action_preview()
            update.action_apply()
        update = self._update(template)
        update.action_preview()
        update.action_apply()
        self.assertFalse(template.ab_barcode_verified)
        self.assertEqual(template.barcode, "SOURCE-001")

    def test_changed_product_identity_does_not_reuse_approved_barcode(self):
        product, template = self._product("BAR-IDENTITY")
        update = self._update(template, source="eplus")
        with patch.object(type(update), "_source_values", return_value=self._source(product, "EPLUS-CORRECT")):
            update.action_preview()
            update.action_apply()
        product.with_context(install_mode=True).code = "BAR-NEW-IDENTITY"
        self.assertEqual(product._prepare_website_product_variant_vals()["barcode"], "SOURCE-001")

    def test_changed_current_barcode_invalidates_preview(self):
        product, template = self._product("BAR-STALE-TARGET")
        update = self._update(template)
        update.action_preview()
        template.barcode = "MANUAL-CHANGE"
        with self.assertRaises(UserError):
            update.action_apply()
        self.assertEqual(template.barcode, "MANUAL-CHANGE")

    def test_changed_source_invalidates_preview(self):
        product, template = self._product("BAR-STALE-SOURCE")
        update = self._update(template)
        update.action_preview()
        product.barcode_ids.name = "CHANGED-SOURCE"
        with self.assertRaises(UserError):
            update.action_apply()
        self.assertEqual(template.barcode, "OLD-001")

    def test_clearing_barcode_requires_explicit_confirmation(self):
        product, template = self._product("BAR-CLEAR", source=False)
        update = self._update(template)
        update.action_preview()
        with self.assertRaises(UserError):
            update.action_apply()
        update.allow_clear = True
        update.action_apply()
        self.assertFalse(template.barcode)

    def test_connection_failure_preserves_products(self):
        product, template = self._product("BAR-OFFLINE")
        update = self._update(template, source="eplus")
        with patch.object(type(update), "_connect_eplus_read", side_effect=RuntimeError("offline")):
            with self.assertRaises(UserError):
                update.action_preview()
        self.assertEqual(update.state, "draft")
        self.assertFalse(update.line_ids)
        self.assertEqual(template.barcode, "OLD-001")

    def test_barcode_update_does_not_expose_connection_credentials(self):
        update_model = self.env["ab_storefront_barcode_update"]
        self.assertFalse(hasattr(update_model, "decrypt_password"))
        self.assertFalse(hasattr(update_model, "connect_eplus"))

    def test_eplus_read_is_parameterized_and_preserves_leading_zero(self):
        product, template = self._product("BAR-'CODE")
        update = self._update(template, source="eplus")
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchall.side_effect = [
            [(product.eplus_serial, product.code, "0012345678905")],
            [(product.eplus_serial, product.code, "0012345678905")],
        ]
        connection = MagicMock()
        connection.cursor.return_value = cursor

        @contextmanager
        def connect(*args, **kwargs):
            yield connection

        with patch.object(type(update), "_connect_eplus_read", connect):
            values = update._source_values()
        self.assertEqual(values[product.id]["barcodes"], ["0012345678905"])
        sql, params = cursor.execute.call_args_list[0].args
        self.assertNotIn(product.code, sql)
        self.assertEqual(params, (product.code,))
        self.assertNotIn("NOLOCK", sql)

    def test_missing_source_does_not_clear_a_product(self):
        product, template = self._product("BAR-MISSING")
        update = self._update(template, source="eplus")
        with patch.object(type(update), "_source_values", return_value={}):
            update.action_preview()
            self.assertTrue(update.has_conflicts)
            with self.assertRaises(UserError):
                update.action_apply()
        self.assertEqual(template.barcode, "OLD-001")

    def test_ordinary_product_editor_cannot_update_barcodes_or_approve_values(self):
        product, template = self._product("BAR-DENIED")
        with self.assertRaises(AccessError):
            template.with_user(self.reader).action_open_barcode_update()
        with self.assertRaises(AccessError):
            template.product_variant_id.with_user(self.reader).write({"barcode": "FORGED"})
        with self.assertRaises(AccessError):
            template.with_user(self.reader).write({"barcode": "FORGED"})
        with self.assertRaises(AccessError):
            template.with_user(self.reader).write({"ab_barcode_verified": True, "ab_barcode_value": "FORGED"})
        with self.assertRaises(AccessError):
            self._update(template, user=self.reader)

    def test_rpc_context_defaults_cannot_forge_approved_values_or_audit(self):
        product, template = self._product("BAR-DEFAULT-FORGERY")
        with self.assertRaises(AccessError):
            self.env["product.template"].with_user(self.manager).with_context(
                default_ab_barcode_verified=True, default_ab_barcode_value="FORGED",
            ).create({"name": "Forged approval"})
        with self.assertRaises(AccessError):
            self.env["ab_storefront_barcode_update"].with_user(self.manager).with_context(
                default_state="applied", default_applied_by=self.manager.id,
            ).create({"template_ids": [Command.set(template.ids)]})

    def test_other_manager_cannot_apply_or_forge_preview(self):
        product, template = self._product("BAR-OWNER")
        update = self._update(template)
        update.action_preview()
        with self.assertRaises(AccessError):
            update.with_user(self.other_manager).action_apply()
        with self.assertRaises(AccessError):
            update.line_ids.with_user(self.manager).write({"new_barcode": "FORGED"})
        with self.assertRaises(AccessError):
            update.write({"state": "applied", "applied_by": self.manager.id})

    def test_applied_audit_cannot_be_changed_deleted_or_replayed(self):
        product, template = self._product("BAR-IMMUTABLE")
        update = self._update(template)
        update.action_preview()
        update.action_apply()
        with self.assertRaises(AccessError):
            update.write({"allow_clear": True})
        with self.assertRaises(AccessError):
            update.unlink()
        with self.assertRaises(UserError):
            update.action_apply()

    def test_cross_company_products_and_history_are_isolated(self):
        product, template = self._product("BAR-OTHER-COMPANY", company_id=self.other_company.id)
        with self.assertRaises(UserError):
            self._update(template)
        manager = self.manager.sudo()
        manager.company_ids |= self.other_company
        update = self.env["ab_storefront_barcode_update"].with_user(manager).with_context(
            allowed_company_ids=self.other_company.ids,
        ).create({"template_ids": [Command.set(template.ids)], "company_id": self.other_company.id})
        with self.assertRaises(AccessError):
            update.with_user(self.other_manager).read(["source"])

    def test_native_product_record_rule_is_checked(self):
        product, template = self._product("BAR-RULE")
        self.env["ir.rule"].create({
            "name": "Deny barcode target writes", "model_id": self.env["ir.model"]._get_id("product.template"),
            "domain_force": repr([("id", "!=", template.id)]), "perm_read": False,
            "perm_write": True, "perm_create": False, "perm_unlink": False,
        })
        with self.assertRaises(AccessError):
            self._update(template)

    def test_inventory_role_does_not_bypass_native_product_write_acl(self):
        product, template = self._product("BAR-NATIVE-ACL")
        readonly_manager = new_test_user(
            self.env, login="barcode_readonly_inventory_manager", groups="base.group_user,stock.group_stock_manager",
        )
        with self.assertRaises(AccessError):
            self._update(template, user=readonly_manager)

    def test_archived_selected_product_can_be_corrected(self):
        product, template = self._product("BAR-ARCHIVED")
        template.active = False
        update = self._update(template)
        update.action_preview()
        update.action_apply()
        self.assertEqual(template.with_context(active_test=False).product_variant_ids.barcode, "SOURCE-001")
        self.assertFalse(template.active)
