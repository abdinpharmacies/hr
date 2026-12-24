from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.addons.website_sale.tests.common import MockRequest

from ..models.live_stock import Website


@tagged("post_install", "-at_install")
class TestStorefrontLiveStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "ab_odoo_replication_override" in cls.env:
            cls.env["ab_odoo_replication_override"].search([
                ("model_name", "in", ["ab_product", "ab_product_card", "ab_store", "ab_uom"]),
                ("active", "=", True),
            ]).write({"active": False})
        cls.website = cls.env.ref("website.default_website")
        cls.company = cls.website.company_id
        cls.warehouse = cls.env["stock.warehouse"].create({
            "name": "Live stock tests", "code": "LSQ", "company_id": cls.company.id,
        })
        cls.website.warehouse_id = cls.warehouse
        units = cls.env["ab_uom"].create([
            {"unit_size": "large", "unit_no": 1},
            {"unit_size": "medium", "unit_no": 1},
            {"unit_size": "small", "unit_no": 2},
        ])
        cls.source = cls.env["ab_product"].create({
            "name": "Live stock source", "code": "LIVE-STOCK-TEST", "default_price": 10,
            "eplus_serial": 202611301, "unit_l_id": units[0].id,
            "unit_m_id": units[1].id, "unit_s_id": units[2].id,
        })
        template = cls.env["product.template"].create({
            "name": "Live stock product", "type": "consu", "is_storable": True,
            "ab_product_id": cls.source.id, "eplus_stock_shown_qty_value": 100,
            "list_price": 10, "is_published": True, "website_id": cls.website.id,
            "company_id": cls.company.id, "taxes_id": [Command.clear()],
        })
        cls.product = template.product_variant_id
        cls.snapshot = cls.env["ab_eplus_stock_snapshot"].create({
            "itm_id": cls.source.eplus_serial, "product_id": cls.source.id, "itm_qty": 4,
        })
        cls.env["stock.quant"].with_context(inventory_mode=True).create({
            "product_id": cls.product.id, "location_id": cls.warehouse.lot_stock_id.id,
            "inventory_quantity": 10,
        }).action_apply_inventory()

    def setUp(self):
        super().setUp()
        for key in list(self.env.cr.cache):
            if isinstance(key, tuple) and key[0] == "ab_storefront_live_stock":
                self.env.cr.cache.pop(key)
        self.patch(type(self.website), "_ab_live_stock_store_ids", lambda website: [71, 72])

    def public_website(self):
        return self.website.with_user(self.website.user_id).with_context(
            website_id=self.website.id, allowed_company_ids=self.company.ids,
        )

    def test_combination_refreshes_only_current_product_without_inventory_write(self):
        website = self.public_website()
        product = self.product.with_env(website.env)
        with MockRequest(product.env, website=website), patch.object(
            type(website), "_ab_fetch_product_stock", return_value={self.source.eplus_serial: 12},
        ) as fetch:
            result = product.product_tmpl_id.with_context(
                website_sale_stock_get_quantity=True,
            )._get_combination_info(product_id=product.id, add_qty=1)
            self.assertEqual(result["free_qty"], 6)
            website._ab_refresh_product_stock(product)
        fetch.assert_called_once_with([self.source.eplus_serial], [71, 72])
        self.assertEqual(self.snapshot.itm_qty, 4)
        self.assertEqual(self.product.with_context(warehouse_id=self.warehouse.id).qty_available, 10)

    def test_live_quantity_is_capped_by_native_stock_and_display_percentage(self):
        self.product.eplus_stock_shown_qty_type = "percentage"
        self.product.eplus_stock_shown_qty_value = 50
        website = self.public_website()
        product = self.product.with_env(website.env)
        with MockRequest(product.env, website=website), patch.object(
            type(website), "_ab_fetch_product_stock", return_value={self.source.eplus_serial: 60},
        ):
            website._ab_refresh_product_stock(product)
            self.assertEqual(website._get_product_available_qty(product), 10)

    def test_successful_empty_read_shows_zero_instead_of_stale_snapshot(self):
        website = self.public_website()
        product = self.product.with_env(website.env)
        with MockRequest(product.env, website=website), patch.object(
            type(website), "_ab_fetch_product_stock", return_value={},
        ):
            website._ab_refresh_product_stock(product)
            self.assertEqual(website._get_product_available_qty(product), 0)

    def test_connection_failure_keeps_previous_available_quantity(self):
        website = self.public_website()
        product = self.product.with_env(website.env)
        with MockRequest(product.env, website=website), patch.object(
            type(website), "_ab_fetch_product_stock", side_effect=UserError("Source unavailable"),
        ) as fetch:
            website._ab_refresh_product_stock(product)
            website._ab_refresh_product_stock(product)
            self.assertEqual(website._get_product_available_qty(product), 2)
        fetch.assert_called_once()

    def test_replica_failure_shows_zero_without_reusing_eplus_snapshot(self):
        website = self.public_website()
        product = self.product.with_env(website.env)
        with (
            MockRequest(product.env, website=website),
            patch.object(type(self.snapshot), "_uses_replica_stock", return_value=True),
            patch.object(type(website), "_ab_fetch_product_stock", side_effect=UserError("offline")) as fetch,
        ):
            website._ab_refresh_product_stock(product)
            website._ab_refresh_product_stock(product)
            self.assertEqual(website._get_product_available_qty(product), 0)
            self.assertEqual(self.snapshot.itm_qty, 4)
        fetch.assert_called_once()

    def test_checkout_rechecks_live_stock_after_successful_partial_sync(self):
        job = self.env["ab_eplus_inventory_sync_job"].create({
            "state": "running", "warehouse_id": self.warehouse.id,
            "location_id": self.warehouse.lot_stock_id.id, "total_count": 100, "processed_count": 1,
        })
        self.env["ab_eplus_inventory_sync_job_line"].create({
            "job_id": job.id, "product_product_id": self.product.id, "state": "unchanged", "target_qty": 10,
        })
        order = self.env["sale.order"].create({
            "partner_id": self.env.user.partner_id.id, "website_id": self.website.id,
            "warehouse_id": self.warehouse.id, "company_id": self.company.id,
        })
        order._cart_add(self.product.id, 1)
        with patch.object(type(self.website), "_ab_fetch_product_stock", return_value={}) as fetch:
            with self.assertRaisesRegex(UserError, "no longer available"), self.env.cr.savepoint():
                order.action_confirm()
        fetch.assert_called_once()
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.picking_ids)

    def test_refresh_batches_product_ids_in_one_external_read(self):
        source = self.source.copy({"code": "LIVE-STOCK-SECOND", "eplus_serial": self.source.eplus_serial + 1})
        template = self.product.product_tmpl_id.copy({"ab_product_id": source.id, "is_published": True})
        with patch.object(type(self.website), "_ab_fetch_product_stock", return_value={}) as fetch:
            self.website._ab_refresh_product_stock(self.product | template.product_variant_id)
        fetch.assert_called_once_with([self.source.eplus_serial, source.eplus_serial], [71, 72])

    def test_unpublished_and_other_website_products_do_not_query_source(self):
        website = self.public_website()
        with patch.object(type(website), "_ab_fetch_product_stock") as fetch:
            self.product.is_published = False
            try:
                website._ab_refresh_product_stock(self.product.with_env(website.env))
            except AccessError:
                pass
            self.product.is_published = True
            other = self.env["website"].create({"name": "Other live stock website", "company_id": self.company.id})
            self.product.website_id = other
            try:
                website._ab_refresh_product_stock(self.product.with_env(website.env))
            except AccessError:
                pass
        fetch.assert_not_called()

    def test_other_company_does_not_query_source(self):
        other = self.env["res.company"].create({"name": "Other live stock company"})
        source = self.source.copy({"code": "LIVE-STOCK-OTHER"})
        template = self.product.product_tmpl_id.copy({
            "name": "Other company stock product", "website_id": False, "company_id": other.id,
            "ab_product_id": source.id, "is_published": True,
        })
        with patch.object(type(self.website), "_ab_fetch_product_stock") as fetch:
            self.website._ab_refresh_product_stock(template.product_variant_id)
        fetch.assert_not_called()

    def test_private_refresh_is_not_exposed_over_rpc(self):
        from odoo.service.model import get_public_method

        with self.assertRaises(AccessError):
            get_public_method(self.website, "_ab_refresh_product_stock")

    def test_total_stock_scope_excludes_inactive_and_sales_disabled_stores(self):
        stores = self.env["ab_store"].create([
            {"name": "Live stock allowed", "code": "LIVE-ALLOWED", "eplus_serial": 77001},
            {"name": "Live stock disabled", "code": "LIVE-DISABLED", "eplus_serial": 77002, "allow_sale": False},
            {"name": "Live stock archived", "code": "LIVE-ARCHIVED", "eplus_serial": 77003, "active": False},
        ])
        with patch.object(type(self.env["ab_replica_db"]), "get_current_from_config", return_value=self.env["ab_replica_db"]):
            scope = Website._ab_live_stock_store_ids(self.website)
        self.assertIn(stores[0].eplus_serial, scope)
        self.assertNotIn(stores[1].eplus_serial, scope)
        self.assertNotIn(stores[2].eplus_serial, scope)

    def test_configured_sales_store_scope_does_not_expand_to_other_stores(self):
        stores = self.env["ab_store"].create([
            {"name": "Live stock configured", "code": "LIVE-CONFIGURED", "eplus_serial": 77011},
            {"name": "Live stock excluded", "code": "LIVE-EXCLUDED", "eplus_serial": 77012},
        ])
        replica = self.env["ab_replica_db"].create({
            "name": "Live stock replica", "allowed_sales_store_ids": [Command.set(stores[0].ids)],
        })
        with patch.object(type(replica), "get_current_from_config", return_value=replica):
            self.assertEqual(Website._ab_live_stock_store_ids(self.website), [stores[0].eplus_serial])

    def test_sql_read_is_parameterized_and_scoped_to_selected_stores(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = [(self.source.eplus_serial, Decimal("12.5"))]
        connection = MagicMock()
        driver = SimpleNamespace(query_timeout=0)
        connection._cn = SimpleNamespace(_conn=driver)
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.execute.side_effect = lambda *args: self.assertEqual(driver.query_timeout, 2)

        @contextmanager
        def connect(records, **kwargs):
            yield connection

        with patch.object(type(self.snapshot), "connect_eplus", connect):
            result = self.website._ab_fetch_product_stock([self.source.eplus_serial], [71, 72])
        query, params = cursor.execute.call_args.args
        self.assertIn("ics.itm_id IN (%s)", query)
        self.assertIn("ics.sto_id IN (%s,%s)", query)
        self.assertIn("READCOMMITTED", query)
        self.assertNotIn("NOLOCK", query)
        self.assertEqual(params, (self.source.eplus_serial, 71, 72))
        self.assertEqual(result, {self.source.eplus_serial: 12.5})
        self.assertEqual(driver.query_timeout, 0)
