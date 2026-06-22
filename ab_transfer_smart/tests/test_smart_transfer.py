# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.ab_transfer_smart.models.ab_transfer_header import (
    SMART_ROW_BRANCH_STOCK_QTY,
    SMART_ROW_LAST_MONTH_SALES,
    SMART_ROW_PREVIOUS_MONTH_SALES,
    SMART_ROW_PRODUCT_SERIAL,
    SMART_ROW_THIRD_MONTH_SALES,
    SMART_ROW_TOTAL_3_MONTHS_SALES,
    SMART_STOCK_METHOD_NORMAL,
    SMART_STOCK_METHOD_WEIGHTED,
)


class TestSmartTransfer(TransactionCase):
    def _create_store_or_skip(self, vals):
        try:
            return self.env["ab_store"].create(vals)
        except ValidationError as error:
            if "Replication Database" in str(error):
                self.skipTest("Replica database blocks creating ab_store test records.")
            raise

    def test_weighted_method_is_default(self):
        defaults = self.env["ab_transfer_header"].default_get(["smart_stock_method"])

        self.assertEqual(defaults["smart_stock_method"], SMART_STOCK_METHOD_WEIGHTED)

    def test_calculate_smart_required_qty(self):
        header = self.env["ab_transfer_header"]

        required_qty = header._calculate_smart_required_qty(
            total_3_months_sales=90,
            branch_stock_qty=10,
            smart_days=60,
        )

        self.assertEqual(required_qty, 50)

    def test_normal_method_planned_qty_uses_90_day_average(self):
        header = self.env["ab_transfer_header"]

        planned_qty = header._calculate_smart_planned_qty(
            total_3_months_sales=900,
            smart_days=60,
            method=SMART_STOCK_METHOD_NORMAL,
        )

        self.assertEqual(planned_qty, 600)

    def test_weighted_method_planned_qty_uses_configured_month_weights(self):
        header = self.env["ab_transfer_header"]

        planned_qty = header._calculate_smart_planned_qty(
            total_3_months_sales=0,
            smart_days=60,
            method=SMART_STOCK_METHOD_WEIGHTED,
            last_month_sales=300,
            previous_month_sales=200,
            third_month_sales=100,
        )

        self.assertAlmostEqual(planned_qty, 460, places=2)

    def test_distributed_qty_uses_source_stock_ratio_when_total_need_exceeds_stock(self):
        header = self.env["ab_transfer_header"]

        distributed_qty = header._calculate_smart_distributed_qty(
            destination_required_qty=30,
            other_branches_required_qty=35,
            source_stock_qty=50,
        )

        self.assertAlmostEqual(distributed_qty, 23.076923, places=5)

    def test_distributed_qty_keeps_destination_need_when_source_covers_total_need(self):
        header = self.env["ab_transfer_header"]

        distributed_qty = header._calculate_smart_distributed_qty(
            destination_required_qty=30,
            other_branches_required_qty=35,
            source_stock_qty=65,
        )

        self.assertEqual(distributed_qty, 30)

    def test_integer_qty_truncates_fractional_distribution(self):
        header = self.env["ab_transfer_header"]

        distributed_qty = header._calculate_smart_distributed_qty(
            destination_required_qty=30,
            other_branches_required_qty=35,
            source_stock_qty=50,
        )

        self.assertEqual(header._calculate_smart_integer_qty(distributed_qty), 23)

    def test_distribution_ratio_recreates_integer_qty_from_source_stock(self):
        header = self.env["ab_transfer_header"]

        distribution_ratio = header._calculate_smart_distribution_ratio(
            qty=23,
            source_stock_qty=50,
        )

        self.assertAlmostEqual(distribution_ratio, 0.46, places=5)
        self.assertAlmostEqual(distribution_ratio * 50, 23, places=5)

    def test_other_branch_store_sql_ids_fallback_uses_sale_stores(self):
        source = self._create_store_or_skip({
            "name": "Smart Source",
            "code": "SMART-SRC",
            "eplus_serial": 101,
            "allow_sale": True,
        })
        destination = self._create_store_or_skip({
            "name": "Smart Destination",
            "code": "SMART-DST",
            "eplus_serial": 102,
            "allow_sale": True,
        })
        other = self._create_store_or_skip({
            "name": "Smart Other",
            "code": "SMART-OTH",
            "eplus_serial": 103,
            "allow_sale": True,
        })
        not_for_sale = self._create_store_or_skip({
            "name": "Smart No Sale",
            "code": "SMART-NO-SALE",
            "eplus_serial": 104,
            "allow_sale": False,
        })
        header = self.env["ab_transfer_header"].new({
            "from_store_id": source.id,
            "to_store_id": destination.id,
        })

        store_sql_ids = header._get_smart_other_branch_store_sql_ids()

        self.assertIn(other.eplus_serial, store_sql_ids)
        self.assertNotIn(source.eplus_serial, store_sql_ids)
        self.assertNotIn(destination.eplus_serial, store_sql_ids)
        self.assertNotIn(not_for_sale.eplus_serial, store_sql_ids)

    def test_other_branch_store_sql_ids_excludes_destination_from_fair_stores(self):
        source = self._create_store_or_skip({
            "name": "Smart Fair Source",
            "code": "SMART-FAIR-SRC",
            "eplus_serial": 201,
        })
        destination = self._create_store_or_skip({
            "name": "Smart Fair Destination",
            "code": "SMART-FAIR-DST",
            "eplus_serial": 202,
        })
        other = self._create_store_or_skip({
            "name": "Smart Fair Other",
            "code": "SMART-FAIR-OTH",
            "eplus_serial": 203,
        })
        header = self.env["ab_transfer_header"].new({
            "from_store_id": source.id,
            "to_store_id": destination.id,
            "fair_store_ids": [(6, 0, (destination | other).ids)],
        })

        store_sql_ids = header._get_smart_other_branch_store_sql_ids()

        self.assertEqual(store_sql_ids, [other.eplus_serial])

    def test_select_smart_source_row_prefers_row_covering_required_qty(self):
        header = self.env["ab_transfer_header"]

        selected = header._select_smart_source_row(
            [
                {"source_id": 1, "qty": 10},
                {"source_id": 2, "qty": 30},
            ],
            required_qty=20,
        )

        self.assertEqual(selected["source_id"], 2)

    def test_smart_row_indexes_use_eplus_product_serial(self):
        header = self.env["ab_transfer_header"]
        row = (1234, "P001", "Product", 20, 10, 1, 2, 3, 90)

        self.assertEqual(header._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL), 1234)
        self.assertEqual(header._smart_row_float(row, SMART_ROW_BRANCH_STOCK_QTY), 10)
        self.assertEqual(header._smart_row_float(row, SMART_ROW_LAST_MONTH_SALES), 1)
        self.assertEqual(header._smart_row_float(row, SMART_ROW_PREVIOUS_MONTH_SALES), 2)
        self.assertEqual(header._smart_row_float(row, SMART_ROW_THIRD_MONTH_SALES), 3)
        self.assertEqual(header._smart_row_float(row, SMART_ROW_TOTAL_3_MONTHS_SALES), 90)

    def test_other_branch_context_uses_cached_sales_and_calculates_need_per_store(self):
        source = self._create_store_or_skip({
            "name": "Smart Cache Source",
            "code": "SMART-CACHE-SRC",
            "eplus_serial": 301,
            "allow_sale": True,
        })
        destination = self._create_store_or_skip({
            "name": "Smart Cache Destination",
            "code": "SMART-CACHE-DST",
            "eplus_serial": 302,
            "allow_sale": True,
        })
        other_1 = self._create_store_or_skip({
            "name": "Smart Cache Other 1",
            "code": "SMART-CACHE-OTH1",
            "eplus_serial": 303,
            "allow_sale": True,
        })
        other_2 = self._create_store_or_skip({
            "name": "Smart Cache Other 2",
            "code": "SMART-CACHE-OTH2",
            "eplus_serial": 304,
            "allow_sale": True,
        })
        today = fields.Date.context_today(self.env["ab_transfer_header"])
        yesterday = today - timedelta(days=1)
        for offset in range(1, 91):
            self.env["ab_sales_per_day_sync_state"].create({
                "sale_date": today - timedelta(days=offset),
                "state": "done",
            })
        self.env["ab_sales_per_day"].create([
            {
                "store_id": other_1.id,
                "product_eplus_serial": 9901,
                "sale_date": yesterday,
                "sales_qty": 90,
            },
            {
                "store_id": other_2.id,
                "product_eplus_serial": 9901,
                "sale_date": yesterday,
                "sales_qty": 90,
            },
        ])
        self.env["ab_sales_inventory"].create([
            {
                "store_id": other_1.id,
                "product_eplus_serial": 9901,
                "balance": 10,
            },
            {
                "store_id": other_2.id,
                "product_eplus_serial": 9901,
                "balance": 35,
            },
        ])
        header = self.env["ab_transfer_header"].new({
            "from_store_id": source.id,
            "to_store_id": destination.id,
            "smart_days": 30,
            "smart_stock_method": SMART_STOCK_METHOD_NORMAL,
            "fair_store_ids": [(6, 0, (other_1 | other_2).ids)],
        })

        context = header._get_smart_other_branches_context_by_serial({
            9901: self.env["ab_product"].browse(),
        })

        self.assertAlmostEqual(context[9901]["stock_qty"], 45)
        self.assertAlmostEqual(context[9901]["month1_sales"], 180)
        self.assertAlmostEqual(context[9901]["required_qty"], 20)

    def test_other_branch_context_requires_completed_sales_cache(self):
        source = self._create_store_or_skip({
            "name": "Smart Missing Cache Source",
            "code": "SMART-MISS-SRC",
            "eplus_serial": 401,
            "allow_sale": True,
        })
        destination = self._create_store_or_skip({
            "name": "Smart Missing Cache Destination",
            "code": "SMART-MISS-DST",
            "eplus_serial": 402,
            "allow_sale": True,
        })
        other = self._create_store_or_skip({
            "name": "Smart Missing Cache Other",
            "code": "SMART-MISS-OTH",
            "eplus_serial": 403,
            "allow_sale": True,
        })
        header = self.env["ab_transfer_header"].new({
            "from_store_id": source.id,
            "to_store_id": destination.id,
            "smart_days": 30,
            "smart_stock_method": SMART_STOCK_METHOD_NORMAL,
            "fair_store_ids": [(6, 0, other.ids)],
        })

        with self.assertRaises(UserError):
            header._get_smart_other_branches_context_by_serial({
                9902: self.env["ab_product"].browse(),
            })
