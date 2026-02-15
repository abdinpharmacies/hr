from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestCashierApi(TransactionCase):
    def setUp(self):
        super().setUp()
        self.store = self.env["ab_store"].create({
            "name": "Cashier Test Store",
            "code": "CASH-TEST",
            "allow_sale": True,
        })
        self.pending_header = self.env["ab_sales_header"].create({
            "store_id": self.store.id,
            "status": "pending",
        })
        self.saved_header = self.env["ab_sales_header"].create({
            "store_id": self.store.id,
            "status": "saved",
        })

        group_user = self.env.ref("base.group_user")
        group_cashier = self.env.ref("ab_sales.group_ab_sales_cashier")
        Users = self.env["res.users"].with_context(no_reset_password=True)

        self.cashier_user = Users.create({
            "name": "Cashier User",
            "login": "cashier_user",
            "email": "cashier_user@example.com",
            "groups_id": [(6, 0, [group_user.id, group_cashier.id])],
        })
        self.normal_user = Users.create({
            "name": "Normal User",
            "login": "normal_user",
            "email": "normal_user@example.com",
            "groups_id": [(6, 0, [group_user.id])],
        })

    def test_pending_list_and_save_idempotent(self):
        api = self.env["ab_sales_cashier_api"].with_user(self.cashier_user)

        payload = api.get_pending_invoices(limit=200)
        invoice_ids = {row["id"] for row in payload["invoices"]}

        self.assertIn(self.pending_header.id, invoice_ids)
        self.assertNotIn(self.saved_header.id, invoice_ids)

        result = api.save_pending_invoice(self.pending_header.id, request_id="req_1")
        self.assertEqual(result["status"], "saved")

        self.pending_header.invalidate_cache(["status"])
        self.assertEqual(self.pending_header.status, "saved")

        second_result = api.save_pending_invoice(self.pending_header.id, request_id="req_2")
        self.assertEqual(second_result["status"], "already_saved")

    def test_cashier_access_required(self):
        api = self.env["ab_sales_cashier_api"].with_user(self.normal_user)
        with self.assertRaises(AccessError):
            api.get_pending_invoices()
