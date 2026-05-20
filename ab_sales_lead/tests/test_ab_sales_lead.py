# -*- coding: utf-8 -*-

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestAbSalesLead(TransactionCase):
    def setUp(self):
        super().setUp()
        self.store = self.env["ab_store"].sudo().create({
            "name": "Lead Test Store",
            "code": "LTS",
        })
        self.uom_category = self.env["ab_product_uom_category"].sudo().create({
            "name": "Lead Test Category",
        })
        self.uom = self.env["ab_product_uom"].sudo().create({
            "name": "Unit",
            "category_id": self.uom_category.id,
            "factor": 1.0,
        })
        self.product_card = self.env["ab_product_card"].sudo().create({
            "name": "Lead Test Product",
        })
        self.product = self.env["ab_product"].sudo().create({
            "product_card_id": self.product_card.id,
            "code": "LEAD-001",
            "uom_category_id": self.uom_category.id,
            "uom_id": self.uom.id,
            "default_price": 15.0,
        })

    def test_special_order_requires_customer_phone(self):
        with self.assertRaises(ValidationError):
            self.env["ab_sales_lead"].sudo().create({
                "lead_type": "special_order",
                "product_id": self.product.id,
                "quantity": 1.0,
            })

    def test_pos_create_lost_sales_lead(self):
        result = self.env["ab_sales_lead"].pos_create_lead({
            "lead_type": "lost_sales",
            "product_id": self.product.id,
            "product_name": "Lead Test Product",
            "product_code": "LEAD-001",
            "store_id": self.store.id,
            "quantity": 2.0,
            "lost_reason": "not_available",
            "notes": "Customer asked for unavailable product.",
        })

        lead = self.env["ab_sales_lead"].browse(result["id"])
        self.assertEqual(lead.source, "pos")
        self.assertEqual(lead.lead_type, "lost_sales")
        self.assertEqual(lead.product_id, self.product)
        self.assertEqual(lead.store_id, self.store)
        self.assertEqual(lead.quantity, 2.0)

    def test_base_user_can_create_but_not_write_lead(self):
        user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Lead POS User",
            "login": "lead_pos_user",
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })

        lead = self.env["ab_sales_lead"].with_user(user).create({
            "lead_type": "lost_sales",
            "product_id": self.product.id,
            "quantity": 1.0,
            "lost_reason": "not_available",
        })
        self.assertTrue(lead.with_user(user).read(["id"]))
        with self.assertRaises(AccessError):
            lead.with_user(user).write({"notes": "Updated by cashier."})
