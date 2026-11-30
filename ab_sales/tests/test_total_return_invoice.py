from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestTotalReturnInvoice(TransactionCase):
    def setUp(self):
        super().setUp()
        self.store = self.env["ab_store"].sudo().create({
            "name": "Test Store",
            "code": "TST",
        })

    def test_full_return_uses_invoice_net_total(self):
        header = self.env["ab_sales_return_header"].sudo().create({
            "store_id": self.store.id,
            "total_sales_net": 123.45,
        })
        self.env["ab_sales_return_line"].sudo().create([
            {
                "header_id": header.id,
                "qty_str": "2",
                "max_returnable_qty": 2.0,
                "sell_price": 10.0,
            },
            {
                "header_id": header.id,
                "qty_str": "3",
                "max_returnable_qty": 3.0,
                "sell_price": 5.0,
            },
        ])

        header._compute_totals()

        self.assertTrue(header._is_total_return_invoice())
        self.assertAlmostEqual(header.total_return_qty, 5.0, places=4)
        self.assertAlmostEqual(header.total_return_value, 123.45, places=2)

    def test_bill_wizard_resumes_selected_draft_only(self):
        wizard = self.env["ab_sales_ui_api"].sudo()
        header = self.env["ab_sales_return_header"].sudo().create({
            "store_id": self.store.id, "origin_header_id": 182699,
        })
        self.assertTrue(wizard._bill_wizard_header_payload(header, "return")["can_return"])
        action = wizard.bill_wizard_open_return_action(-header.id)
        self.assertEqual(action["params"]["return_header_id"], header.id)
        self.assertTrue(action["params"]["resume_existing_return"])
        header.status = "saved"
        self.assertFalse(wizard._bill_wizard_header_payload(header, "return")["can_return"])
        with self.assertRaises(UserError):
            wizard.bill_wizard_open_return_action(-header.id)

    def test_rejected_return_snapshot_preserves_draft(self):
        header = self.env["ab_sales_return_header"].sudo().new({
            "store_id": self.store.id, "origin_header_id": 182699, "branch_return_id": 1877,
            "status": "prepending",
        })
        config = self.env["ab_sales_branch_rpc_config"].new({"store_id": self.store.id, "db_serial": 1})
        response = {"db_serial": 1, "store_eplus_serial": int(self.store.eplus_serial), "invoice": 182699,
                    "status": "rejected", "lines": []}
        with patch.object(type(self.env["ab_sales_branch_client"]), "_config", return_value=config):
            for reason in (None, "Branch declined this return"):
                if reason:
                    response["message"] = reason
                with self.assertRaisesRegex(UserError, reason or "182699"):
                    header._branch_snapshot(response)
                self.assertEqual(header.status, "prepending")
                self.assertEqual(header.branch_return_id, 1877)
            response.update(branch_return_id=1877, sales_return_id=0, f_transaction_id=0,
                            total_sales_net=100.0, total_return_value=0.0)
            self.assertIn("182699", header._branch_snapshot(response, preview=True))
            self.assertEqual(header.status, "prepending")
            for changes in ({"branch_return_id": 1878}, {"sales_return_id": 12}, {"f_transaction_id": 13}):
                with self.assertRaises(UserError):
                    header._branch_snapshot(dict(response, **changes), preview=True)

    def test_partial_return_keeps_line_sum(self):
        header = self.env["ab_sales_return_header"].sudo().create({
            "store_id": self.store.id,
            "total_sales_net": 123.45,
        })
        self.env["ab_sales_return_line"].sudo().create([
            {
                "header_id": header.id,
                "qty_str": "1",
                "max_returnable_qty": 2.0,
                "sell_price": 10.0,
            },
            {
                "header_id": header.id,
                "qty_str": "3",
                "max_returnable_qty": 3.0,
                "sell_price": 5.0,
            },
        ])

        header._compute_totals()

        self.assertFalse(header._is_total_return_invoice())
        self.assertAlmostEqual(header.total_return_qty, 4.0, places=4)
        self.assertAlmostEqual(header.total_return_value, 25.0, places=2)
