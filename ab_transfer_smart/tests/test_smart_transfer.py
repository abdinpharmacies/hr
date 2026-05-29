# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase

from odoo.addons.ab_transfer_smart.models.ab_transfer_header import (
    SMART_ROW_BRANCH_STOCK_QTY,
    SMART_ROW_PRODUCT_SERIAL,
    SMART_ROW_TOTAL_3_MONTHS_SALES,
)


class TestSmartTransfer(TransactionCase):
    def test_calculate_smart_required_qty(self):
        header = self.env["ab_transfer_header"]

        required_qty = header._calculate_smart_required_qty(
            total_3_months_sales=90,
            branch_stock_qty=10,
            smart_days=60,
        )

        self.assertEqual(required_qty, 50)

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
        self.assertEqual(header._smart_row_float(row, SMART_ROW_TOTAL_3_MONTHS_SALES), 90)
