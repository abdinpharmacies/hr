from odoo.tests.common import TransactionCase


class TestPosPriceBadges(TransactionCase):
    def _create_product(self, code, default_price, is_priced=None, is_medicine=True):
        card = self.env["ab_product_card"].sudo().create({
            "name": code,
            "is_medicine": is_medicine,
        })
        product = self.env["ab_product"].sudo().create({
            "product_card_id": card.id,
            "code": code,
            "default_price": default_price,
        })
        if is_priced is not None:
            self.env["ab_product_priced"].sudo().create({
                "product_id": product.id,
                "is_priced": is_priced,
            })
        return product

    def _price_line(self, product):
        return self.env["ab_sales_line"].new({
            "product_id": product.id,
            "inventory_json": {
                "data": [
                    {"price": 7.0, "qty": 5.0},
                    {"price": 15.0, "qty": 2.0},
                    {"price": 12.0, "qty": 3.0},
                ],
            },
        })

    def test_unpriced_product_uses_highest_available_price_only(self):
        product = self._create_product("POS-HIGH-ONLY", 10.0, False)
        items = self.env["ab_sales_pos_api"].sudo()._available_prices_list(self._price_line(product))

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["price"], 15.0)
        self.assertEqual(items[0]["qty"], 2.0)

    def test_priced_product_keeps_all_available_prices(self):
        product = self._create_product("POS-ALL-PRICES", 10.0, True)
        items = self.env["ab_sales_pos_api"].sudo()._available_prices_list(self._price_line(product))

        self.assertEqual([item["price"] for item in items], [10.0, 7.0, 12.0, 15.0])

    def test_is_priced_search_uses_priced_product_rows(self):
        unpriced = self._create_product("POS-SEARCH-UNPRICED", 10.0, False)
        priced = self._create_product("POS-SEARCH-PRICED", 10.0, True, is_medicine=False)
        default_priced = self._create_product("POS-SEARCH-DEFAULT", 10.0, is_medicine=True)
        default_unpriced = self._create_product("POS-SEARCH-DEFAULT-NO", 10.0, is_medicine=False)
        Product = self.env["ab_product"].sudo()

        self.assertIn(priced, Product.search([("is_priced", "=", True)]))
        self.assertIn(default_priced, Product.search([("is_priced", "=", True)]))
        self.assertNotIn(unpriced, Product.search([("is_priced", "=", True)]))
        self.assertNotIn(default_unpriced, Product.search([("is_priced", "=", True)]))
        self.assertIn(unpriced, Product.search([("is_priced", "=", False)]))
        self.assertIn(default_unpriced, Product.search([("is_priced", "=", False)]))
        self.assertNotIn(priced, Product.search([("is_priced", "=", False)]))
        self.assertNotIn(default_priced, Product.search([("is_priced", "=", False)]))
