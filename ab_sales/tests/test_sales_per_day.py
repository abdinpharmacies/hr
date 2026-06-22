# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestSalesPerDay(TransactionCase):
    def _create_store_or_skip(self, vals):
        try:
            return self.env["ab_store"].create(vals)
        except ValidationError as error:
            if "Replication Database" in str(error):
                self.skipTest("Replica database blocks creating ab_store test records.")
            raise

    def test_replace_sales_day_deletes_existing_day_and_bulk_inserts_rows(self):
        SalesPerDay = self.env["ab_sales_per_day"]
        sale_date = fields.Date.context_today(self.env["ab_sales_per_day"]) - timedelta(days=1)
        store = self._create_store_or_skip({
            "name": "Sales Cache Store",
            "code": "SPD",
            "eplus_serial": 7001,
        })
        SalesPerDay.create({
            "store_id": store.id,
            "product_eplus_serial": 1001,
            "sale_date": sale_date,
            "sales_qty": 12,
        })

        rows_synced = SalesPerDay._replace_sales_day(sale_date, [
            {
                "store_id": store.id,
                "product_eplus_serial": 1002,
                "sale_date": sale_date,
                "sales_qty": 5.5,
            },
        ])

        self.assertEqual(rows_synced, 1)
        self.assertFalse(SalesPerDay.search([
            ("store_id", "=", store.id),
            ("product_eplus_serial", "=", 1001),
            ("sale_date", "=", sale_date),
        ]))
        inserted = SalesPerDay.search([
            ("store_id", "=", store.id),
            ("product_eplus_serial", "=", 1002),
            ("sale_date", "=", sale_date),
        ])
        self.assertEqual(len(inserted), 1)
        self.assertEqual(inserted.sales_qty, 5.5)

    def test_ensure_sync_states_creates_missing_days_only_once(self):
        SalesPerDay = self.env["ab_sales_per_day"]
        State = self.env["ab_sales_per_day_sync_state"]
        end_date = fields.Date.context_today(SalesPerDay) - timedelta(days=1)
        start_date = end_date - timedelta(days=2)

        SalesPerDay._ensure_sync_states(start_date, end_date)
        SalesPerDay._ensure_sync_states(start_date, end_date)

        states = State.search([
            ("sale_date", ">=", start_date),
            ("sale_date", "<=", end_date),
        ])
        self.assertEqual(len(states), 3)
        self.assertEqual(set(states.mapped("state")), {"pending"})
