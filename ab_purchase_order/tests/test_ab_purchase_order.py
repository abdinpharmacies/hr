from odoo.tests.common import TransactionCase


class TestAbPurchaseOrder(TransactionCase):
    def setUp(self):
        super().setUp()
        self.group_user = self.env.ref("ab_purchase_order.group_ab_purchase_order_user")
        self.store = self.env["ab_store"].create(
            {
                "name": "Test Store",
                "code": "TS01",
                "allow_purchase": True,
                "allow_sale": True,
            }
        )
        self.base_card = self.env["ab_product_card"].create({"name": "AXE DARK"})
        self.product_1 = self.env["ab_product"].create(
            {
                "product_card_id": self.base_card.id,
                "name": "AXE DARK OFFER",
                "code": "1",
                "eplus_serial": 1001,
                "allow_purchase": True,
                "allow_sale": True,
            }
        )
        self.product_2 = self.env["ab_product"].create(
            {
                "product_card_id": self.base_card.id,
                "name": "AXE DARK",
                "code": "2",
                "eplus_serial": 1002,
                "allow_purchase": True,
                "allow_sale": True,
            }
        )
        self.sales_header = self.env["ab_sales_header"].create(
            {
                "store_id": self.store.id,
                "status": "saved",
            }
        )
        self.env["ab_sales_line"].create(
            {
                "header_id": self.sales_header.id,
                "product_id": self.product_1.id,
                "qty_str": "11",
            }
        )
        self.env["ab_sales_line"].create(
            {
                "header_id": self.sales_header.id,
                "product_id": self.product_2.id,
                "qty_str": "10",
            }
        )
        self.env["ab_sales_inventory"].create(
            {
                "store_id": self.store.id,
                "product_eplus_serial": self.product_1.eplus_serial,
                "balance": 5.0,
            }
        )
        self.env["ab_sales_inventory"].create(
            {
                "store_id": self.store.id,
                "product_eplus_serial": self.product_2.eplus_serial,
                "balance": 3.0,
            }
        )

    def _create_user(self, name, login):
        return self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": name,
                "login": login,
                "email": f"{login}@example.com",
                "groups_id": [(6, 0, [self.group_user.id])],
            }
        )

    def test_analyze_save_and_profile_tracking(self):
        api = self.env["ab_purchase_order_api"]
        order = self.env["ab_purchase_order"].create(
            {
                "analysis_days": 30,
                "store_ids": [(6, 0, [self.store.id])],
            }
        )

        payload = api.analyze_order(order.id, store_ids=[self.store.id], analysis_days=30)
        self.assertEqual(payload["order"]["summary_count"], 2)
        self.assertEqual(payload["order"]["line_count"], 2)

        order.invalidate_cache()
        self.assertEqual(len(order.summary_ids), 2)
        self.assertEqual(sum(order.summary_ids.mapped("need_qty")), 13.0)

        changed_lines = []
        for line in order.line_ids:
            next_qty = 8.0 if line.product_id == self.product_1 else 5.0
            changed_lines.append({"id": line.id, "selected_qty": next_qty})
        api.save_order(
            order.id,
            store_ids=[self.store.id],
            analysis_days=30,
            lines=changed_lines,
        )

        profiles = self.env["ab_purchase_order_user_profile"].search(
            [("user_id", "=", self.env.user.id), ("product_id", "in", [self.product_1.id, self.product_2.id])],
        )
        self.assertEqual(len(profiles), 2)
        profile_by_product = {profile.product_id.id: profile for profile in profiles}
        self.assertEqual(profile_by_product[self.product_1.id].last_total_qty, 8.0)
        self.assertEqual(profile_by_product[self.product_2.id].last_total_qty, 5.0)
        self.assertEqual(
            sorted(order.change_ids.filtered(lambda change: change.change_level == "line").mapped("new_qty")),
            [5.0, 8.0],
        )

    def test_record_rule_only_own_orders(self):
        user_a = self._create_user("Planner A", "planner_a")
        user_b = self._create_user("Planner B", "planner_b")
        order = self.env["ab_purchase_order"].with_user(user_a).create({})

        visible_for_b = self.env["ab_purchase_order"].with_user(user_b).search_count([("id", "=", order.id)])
        visible_for_a = self.env["ab_purchase_order"].with_user(user_a).search_count([("id", "=", order.id)])

        self.assertEqual(visible_for_b, 0)
        self.assertEqual(visible_for_a, 1)
