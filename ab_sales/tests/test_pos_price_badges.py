from psycopg2 import IntegrityError

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger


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
            self.env["ab_product_metadata"].sudo().create({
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

    def test_product_priced_import_resolves_product_code(self):
        product = self._create_product("POS-IMPORT-CODE", 10.0)
        flag = self.env["ab_product_metadata"].sudo().create({
            "product_code": product.code,
            "is_priced": False,
        })

        self.assertEqual(flag.product_id, product)
        self.assertEqual(flag.product_code, product.code)
        self.assertFalse(product.is_priced)

    def test_product_priced_import_resolves_inactive_product_code(self):
        product = self._create_product("POS-IMPORT-INACTIVE", 10.0)
        product.active = False

        flag = self.env["ab_product_metadata"].sudo().create({
            "product_code": product.code,
            "is_priced": True,
        })

        self.assertEqual(flag.product_id, product)
        self.assertEqual(flag.product_code, product.code)

    def test_product_priced_write_resolves_product_code(self):
        first_product = self._create_product("POS-IMPORT-WRITE-1", 10.0)
        second_product = self._create_product("POS-IMPORT-WRITE-2", 10.0)
        flag = self.env["ab_product_metadata"].sudo().create({
            "product_id": first_product.id,
            "is_priced": True,
        })

        flag.write({"product_code": second_product.code})

        self.assertEqual(flag.product_id, second_product)
        self.assertEqual(flag.product_code, second_product.code)

    @mute_logger("odoo.sql_db")
    def test_product_metadata_is_unique_per_product(self):
        product = self._create_product("POS-METADATA-UNIQUE", 10.0)
        Metadata = self.env["ab_product_metadata"].sudo()
        Metadata.create({
            "product_id": product.id,
            "is_priced": True,
        })

        try:
            Metadata.create({
                "product_code": product.code,
                "is_priced": False,
            })
        except IntegrityError as ex:
            self.assertIn("ab_product_metadata_uniq_product_id", ex.pgerror)
        else:
            self.fail("Duplicate product metadata should violate the unique product constraint.")

    def test_product_priced_import_rejects_unknown_product_code(self):
        with self.assertRaises(UserError):
            self.env["ab_product_metadata"].sudo().create({
                "product_code": "POS-IMPORT-MISSING",
                "is_priced": True,
            })
