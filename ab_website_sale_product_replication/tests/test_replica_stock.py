from datetime import timedelta
from unittest.mock import MagicMock, patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestReplicaStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        policies = cls.env["ab_odoo_replication_override"].search([
            ("model_name", "in", ["ab_product", "ab_product_card", "ab_store", "ab_uom"]),
            ("active", "=", True),
        ])
        policies.active = False
        cls.unit = cls.env["ab_uom"].create({"unit_size": "small", "unit_no": 12})
        cls.product = cls.env["ab_product"].create({
            "product_card_name": "Replica stock regression", "code": "REPLICA-STOCK-TEST",
            "eplus_serial": 99178201, "unit_s_id": cls.unit.id,
        })
        cls.store = cls.env["ab_store"].create({
            "name": "Replica test branch", "code": "REPLICA-STOCK-BRANCH", "eplus_serial": 99178202,
        })
        policies.active = True
        cls.reader = new_test_user(cls.env, login="replica_stock_reader", groups="base.group_user")
        cls.snapshot = cls.env["ab_eplus_stock_snapshot"]
        cls.env["ir.config_parameter"].sudo().set_param(
            "ab_website_sale_product_replication.stock_source", "replica",
        )

    def _connection(self, balance=2.5, serial=None, source_store=None, stamp=None):
        connection = MagicMock()
        stamp = stamp or fields.Datetime.to_string(fields.Datetime.now())

        def execute(model, method, args, kwargs=None):
            self.assertEqual(model, "ab_sales_inventory")
            self.assertEqual(method, "read_group")
            if args[2] == ["store_id"]:
                return [{"store_id": [self.store.id, self.store.name], "__count": 1,
                         "write_date": stamp, "balance": balance}]
            return [{"store_id": [source_store or self.store.id, self.store.name],
                     "product_eplus_serial": serial or self.product.eplus_serial,
                     "balance": balance}]

        connection.execute_kw.side_effect = execute
        return connection

    def test_source_large_units_are_converted_to_small_units_without_rounding(self):
        connection = self._connection(balance=0.13)
        rows = self.snapshot._replica_stock_rows(connection, {self.store.id: self.store})
        self.assertAlmostEqual(rows[0]["itm_qty"], 1.56)
        self.assertEqual(rows[0]["sto_id"], self.store.eplus_serial)
        self.assertEqual(rows[0]["extra_data"]["source"], "replica")
        self.assertEqual(connection.execute_kw.call_args_list[1].args[2][0], [
            ("store_id", "in", [self.store.id]),
        ])

    def test_cross_branch_source_row_is_rejected(self):
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_rows(
                self._connection(source_store=self.store.id + 1), {self.store.id: self.store},
            )

    def test_unrequested_product_is_rejected(self):
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_rows(
                self._connection(), {self.store.id: self.store}, [self.product.eplus_serial + 1],
            )

    def test_stale_stock_is_rejected(self):
        stale = fields.Datetime.to_string(fields.Datetime.now() - timedelta(hours=7))
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_rows(self._connection(stamp=stale), {self.store.id: self.store})

    def test_changing_source_is_rejected(self):
        connection = self._connection()
        marker = {self.store.id: (1, "2026-12-24 01:00:00", 2.5)}
        with patch.object(type(self.snapshot), "_replica_stock_marker", side_effect=[marker, {}]):
            with self.assertRaises(UserError):
                self.snapshot._replica_stock_rows(connection, {self.store.id: self.store})

    def test_configured_freshness_limit_is_enforced(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "ab_website_sale_product_replication.stock_max_age_seconds", "3600",
        )
        stale = fields.Datetime.to_string(fields.Datetime.now() - timedelta(hours=2))
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_rows(self._connection(stamp=stale), {self.store.id: self.store})

    def test_non_finite_quantity_is_rejected(self):
        for balance in (float("nan"), float("inf"), 1e308):
            with self.assertRaises(UserError):
                self.snapshot._replica_stock_rows(self._connection(balance=balance), {self.store.id: self.store})

    def test_reader_cannot_open_source_scope(self):
        with self.assertRaises(AccessError):
            self.snapshot.with_user(self.reader).sudo(False)._replica_stock_stores()

    def test_requested_branch_must_be_allowed(self):
        with patch.object(type(self.env["ab_replica_db"]), "get_current_from_config", return_value=False):
            with self.assertRaises(AccessError):
                self.snapshot._replica_stock_stores([self.store.eplus_serial + 1])

    def test_source_branch_mapping_validates_stable_code(self):
        connection = MagicMock()
        connection.execute_kw.return_value = [{
            "id": self.store.id, "eplus_serial": self.store.eplus_serial, "code": "WRONG-CODE",
        }]
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_store_map(connection, self.store)

    def test_replica_mode_blocks_direct_eplus(self):
        with self.assertRaises(UserError):
            self.snapshot.connect_eplus()

    def test_replica_catalog_uses_replicated_products(self):
        names = self.snapshot._fetch_eplus_catalog_names([self.product.eplus_serial])
        self.assertEqual(names[self.product.eplus_serial][0][0], self.product.code)
        catalog = self.snapshot._fetch_image_fallback_catalog([self.product.code])
        self.assertEqual(catalog[self.product.code][0]["item_id"], self.product.eplus_serial)

    def test_branch_import_failure_keeps_previous_snapshot(self):
        snapshot = self.env["ab_eplus_stock_snapshot_store"].create({
            "itm_id": self.product.eplus_serial, "sto_id": self.store.eplus_serial,
            "product_id": self.product.id, "itm_qty": 24,
        })

        def failing_source(records):
            yield []
            raise UserError("Incomplete source")

        with patch.object(type(self.snapshot), "_fetch_eplus_stock_store_rows", failing_source):
            with self.assertRaises(UserError):
                self.snapshot._refresh_branch_stock_from_eplus()
        snapshot.invalidate_recordset()
        self.assertTrue(snapshot.active)
        self.assertEqual(snapshot.itm_qty, 24)

    def test_unknown_source_product_is_rejected(self):
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_rows(
                self._connection(serial=self.product.eplus_serial + 1), {self.store.id: self.store},
            )

    def test_missing_branch_marker_is_rejected(self):
        connection = MagicMock()
        connection.execute_kw.return_value = []
        with self.assertRaises(UserError):
            self.snapshot._replica_stock_marker(connection, [self.store.id])

    def test_branch_drop_guard_compares_only_allowed_branches(self):
        branch_model = self.env["ab_eplus_stock_snapshot_store"]
        with (
            patch.object(type(self.snapshot), "_replica_stock_stores", return_value=self.store),
            patch.object(type(self.snapshot), "action_refresh_branch_stock_from_eplus"),
            patch.object(type(branch_model), "search_count", return_value=100) as count,
        ):
            self.snapshot._refresh_branches_after_replication()
        self.assertEqual(count.call_count, 2)
        for call in count.call_args_list:
            self.assertIn(("sto_id", "in", [self.store.eplus_serial]), list(call.args[0]))

    def test_live_source_failure_does_not_attempt_eplus(self):
        with (
            patch.object(type(self.snapshot), "_replica_stock_stores", return_value=self.store),
            patch.object(type(self.snapshot), "_replica_stock_connection", side_effect=UserError("offline")),
            patch.object(type(self.snapshot), "connect_eplus") as eplus,
        ):
            with self.assertRaises(UserError):
                self.snapshot._fetch_live_stock_quantities([self.product.eplus_serial], [self.store.eplus_serial])
            eplus.assert_not_called()
