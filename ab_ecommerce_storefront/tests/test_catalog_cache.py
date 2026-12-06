from datetime import timedelta
from unittest.mock import patch

from lxml import html
from werkzeug.test import EnvironBuilder

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.http import Request, Response, root
from odoo.tests import tagged
from odoo.tests.common import HttpCase, TransactionCase, new_test_user
from odoo.addons.website_sale.tests.common import MockRequest

from ..controllers.catalog import AbStorefrontCatalog
from ..controllers.shop import AbEcommerceStorefrontShop, _PRICE_RANGE_CACHE


@tagged("post_install", "-at_install")
class TestStorefrontCatalogCache(TransactionCase):
    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")
        self.public = self.website.with_user(self.website.user_id).with_context(
            website_id=self.website.id, lang="en_US", allowed_company_ids=self.website.company_id.ids,
        )
        _PRICE_RANGE_CACHE.clear()
        self.env.registry.clear_cache()

    def test_category_cache_reused_without_queries(self):
        self.public._ab_storefront_category_rows()
        before = self.cr.sql_log_count
        self.public._ab_storefront_category_rows()
        self.assertEqual(self.cr.sql_log_count, before)

    def test_public_category_roots_reuse_scoped_rows(self):
        categories = self.public.env["product.public.category"]
        domain = self.public.website_domain() & fields.Domain("parent_id", "=", False)
        domain &= fields.Domain("has_published_products", "=", True)
        expected = categories.search(domain, order="sequence, name, id")
        self.public._ab_storefront_category_rows()
        before = self.cr.sql_log_count
        actual = self.public._ab_storefront_categories(limit=None)
        self.assertEqual(self.public._ab_storefront_categories(limit=3), expected[:3])
        self.assertEqual(self.cr.sql_log_count, before)
        self.assertEqual(actual, expected)
        self.assertFalse(actual.env.su)

    def test_category_name_and_order_invalidated(self):
        before = self.public._ab_storefront_category_rows()
        self.assertTrue(before)
        category = self.env["product.public.category"].browse(before[0][0])
        category.write({"name": "Catalog cache renamed", "sequence": -1000})
        after = self.public._ab_storefront_category_rows()
        self.assertEqual(after[0][0], category.id)
        self.assertEqual(after[0][3], "Catalog cache renamed")

    def test_publication_changes_category_visibility(self):
        category = self.env["product.public.category"].create({"name": "Cache publication", "website_id": self.website.id})
        product = self.env["product.template"].create({
            "name": "Cache publication product", "sale_ok": True, "is_published": True,
            "website_id": self.website.id, "public_categ_ids": [fields.Command.set(category.ids)],
        })
        self.assertIn(category.id, [row[0] for row in self.public._ab_storefront_category_rows()])
        product.is_published = False
        self.assertNotIn(category.id, [row[0] for row in self.public._ab_storefront_category_rows()])

    def test_imported_category_does_not_expand_shop_navigation(self):
        category = self.env["product.public.category"].create({
            "name": "Imported brand category", "website_id": self.website.id,
        })
        self.env["product.template"].create({
            "name": "Imported brand product", "sale_ok": True, "is_published": True,
            "website_id": self.website.id, "public_categ_ids": [fields.Command.set(category.ids)],
        })
        rows = self.public._ab_storefront_category_rows()
        self.assertIn(category.id, [row[0] for row in rows])
        roots = [row[0] for row in rows if not row[1]]
        self.assertNotIn(category.id, [node["id"] for node in self.public._ab_storefront_category_tree(roots)])
        self.assertNotIn("Imported brand category", [item["label"] for item in self.public._ab_storefront_header_category_menu()])

    def test_website_and_user_isolation(self):
        other = self.env["website"].create({"name": "Catalog other website", "company_id": self.website.company_id.id})
        category = self.env["product.public.category"].create({"name": "Other website category", "website_id": other.id})
        self.env["product.template"].create({
            "name": "Other website product", "sale_ok": True, "is_published": True,
            "website_id": other.id, "public_categ_ids": [fields.Command.set(category.ids)],
        })
        self.assertNotIn(category.id, [row[0] for row in self.public._ab_storefront_category_rows()])
        with self.assertRaises(AccessError):
            category.with_user(self.website.user_id).write({"name": "Forbidden"})

    def test_language_cache_isolation(self):
        english = self.public._ab_storefront_category_rows()
        arabic = self.public.with_context(lang="ar_001")._ab_storefront_category_rows()
        self.assertEqual({row[0] for row in english}, {row[0] for row in arabic})
        self.assertNotEqual({row[0]: row[3] for row in english}, {row[0]: row[3] for row in arabic})
        self.assertEqual(english, self.public._ab_storefront_category_rows())

    def test_category_translation_editor_invalidates_cache(self):
        arabic = self.public.with_context(lang="ar_001")
        before = arabic._ab_storefront_category_rows()
        category = self.env["product.public.category"].browse(before[0][0])
        category.update_field_translations("name", {"ar_001": "قسم اختبار الكاش"})
        after = dict((row[0], row[3]) for row in arabic._ab_storefront_category_rows())
        self.assertEqual(after[category.id], "قسم اختبار الكاش")

    def test_context_scope_tracks_customer_pricelist_and_warehouse(self):
        controller = AbStorefrontCatalog()
        with MockRequest(self.public.env, website=self.public) as req:
            original = controller._ab_catalog_scope()
            pricelist = self.env["product.pricelist"].create({"name": "Catalog scope pricelist"})
            req.pricelist = pricelist
            changed = controller._ab_catalog_scope()
            self.assertNotEqual(original, changed)
            req.env = self.env
            self.assertNotEqual(changed, controller._ab_catalog_scope())
            warehouse = self.env["stock.warehouse"].create({
                "name": "Catalog scope warehouse", "code": "CSC", "company_id": self.website.company_id.id,
            })
            before_warehouse = controller._ab_catalog_scope()
            self.website.warehouse_id = warehouse
            self.assertNotEqual(before_warehouse, controller._ab_catalog_scope())

    def test_uncommitted_rows_do_not_enter_shared_cache(self):
        before = self.public._ab_storefront_category_rows()
        category = self.env["product.public.category"].browse(before[0][0])
        with self.assertRaises(ValueError), self.cr.savepoint():
            category.name = "Uncommitted category"
            with patch.object(type(self.public), "_ab_storefront_category_rows_cached") as cached:
                self.assertIn("Uncommitted category", [row[3] for row in self.public._ab_storefront_category_rows()])
                cached.assert_not_called()
            raise ValueError("rollback")
        self.assertEqual(before, self.public._ab_storefront_category_rows())

    def render(self, page=0, headers=None, params=None, pricelist_id=None, path=None, price_range_mode=None, lang="en_US", query_string=None, price_range_source="/shop/category", user=None, wishlist_ids=None):
        params = params or {}
        path = path or (
            "/ab/storefront/catalog/price-range" if price_range_mode else
            "/shop" if not page else f"/shop/page/{page}"
        )
        website = (self.public.with_user(user) if user else self.public).with_context(lang=lang)
        env = website.env
        with MockRequest(
            env, website=website, path=path, context=env.context, routing=False,
            website_sale_current_pl=pricelist_id,
        ) as req:
            req.httprequest = EnvironBuilder(
                path=path, base_url="http://localhost", headers=headers, query_string=query_string,
            ).get_request()
            req.httprequest.app = root
            req.params = params.copy()
            req.session["force_website_id"] = False
            req.session["wishlist_ids"] = wishlist_ids or []
            req.session.sid = "0" * 64
            req.is_frontend = True
            req.is_frontend_multilang = True
            req.debug = ""
            req.csrf_token = lambda *args, **kwargs: "catalog-test-token"
            req.render = lambda template, qcontext=None, **kwargs: Response(template=template, qcontext=qcontext, uid=env.uid)
            req.make_response = lambda *args, **kwargs: Request.make_response(req, *args, **kwargs)
            req.make_json_response = lambda *args, **kwargs: Request.make_json_response(req, *args, **kwargs)
            env["ir.http"].routing_map()
            root.get_db_router.return_value.bind.return_value.build.return_value = path
            if price_range_mode:
                response = AbStorefrontCatalog.ab_storefront_catalog_price_range.__wrapped__(
                    AbStorefrontCatalog(), mode=price_range_mode, source=price_range_source,
                )
                response.flatten()
                return response
            return AbStorefrontCatalog.shop.__wrapped__(AbStorefrontCatalog(), page=page, **params)

    def test_guest_wishlist_is_shared_by_cards_and_refreshed_between_requests(self):
        products = self.env["product.template"].create([
            {
                "name": f"Card wishlist fixture {index}", "type": "service",
                "sale_ok": True, "is_published": True, "website_id": self.website.id,
                "list_price": 100,
            }
            for index in range(3)
        ])
        wish = self.env["product.wishlist"].create({
            "product_id": products[0].product_variant_id.id, "website_id": self.website.id,
        })
        params = {"search": "Card wishlist fixture"}
        for language in ("en_US", "ar_001"):
            response = self.render(params=params, wishlist_ids=wish.ids, lang=language)
            grid = html.fromstring(response.get_data()).xpath("//*[@id='products_grid']")[0]
            self.assertEqual(len(grid.xpath(".//button[@data-action='o_wishlist']")), 3)
            self.assertEqual(grid.xpath(".//button[@aria-pressed='true']/@data-product-product-id"), [str(wish.product_id.id)])
            wishlist_type = type(self.public.env["product.wishlist"])
            original = wishlist_type.current
            with patch.object(wishlist_type, "current", autospec=True, side_effect=original) as current:
                partial = self.render(
                    params=params, wishlist_ids=wish.ids, lang=language,
                    headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": grid.get("data-ab-catalog-scope")},
                )
                self.assertEqual(current.call_count, 1)
            self.assertEqual(html.tostring(grid, with_tail=False), html.tostring(html.fromstring(partial.get_json()["grid"]), with_tail=False))
        wish.active = False
        refreshed = html.fromstring(self.render(params=params, wishlist_ids=wish.ids).get_data())
        self.assertFalse(refreshed.xpath("//*[@id='products_grid']//button[@aria-pressed='true']"))
        with self.assertRaises(AccessError):
            wish.with_user(self.website.user_id).read(["product_id"])

    def test_portal_wishlist_preserves_owner_website_and_publication_filters(self):
        users = [
            new_test_user(self.env, login=f"catalog-wishlist-{index}", groups="base.group_portal", context={"no_reset_password": True})
            for index in range(2)
        ]
        products = self.env["product.template"].create([
            {
                "name": f"Portal wishlist fixture {index}", "type": "service", "sale_ok": True,
                "is_published": index != 3, "website_id": self.website.id, "list_price": 100,
            }
            for index in range(4)
        ])
        other_website = self.env["website"].create({"name": "Wishlist other website", "company_id": self.website.company_id.id})
        wishes = self.env["product.wishlist"].create([
            {"product_id": product.product_variant_id.id, "partner_id": user.partner_id.id, "website_id": website.id}
            for product, user, website in (
                (products[0], users[0], self.website), (products[1], users[1], self.website),
                (products[2], users[0], other_website), (products[3], users[0], self.website),
            )
        ])
        for user, product in zip(users, products):
            response = self.render(params={"search": "Portal wishlist fixture"}, user=user)
            document = html.fromstring(response.get_data())
            self.assertEqual(response.qcontext["ab_shop_wishlist_product_ids"], {product.product_variant_id.id})
            self.assertEqual(document.xpath("//*[@id='products_grid']//button[@aria-pressed='true']/@data-product-product-id"), [str(product.product_variant_id.id)])
        with self.assertRaises(AccessError):
            wishes[1].with_user(users[0]).read(["product_id"])

    def test_card_wishlist_fallback_matches_empty_shared_membership(self):
        params = {"search": "A product that does not exist"}
        empty = self.render(params=params)
        self.assertEqual(empty.qcontext["ab_shop_wishlist_product_ids"], set())
        shared = html.fromstring(self.render().get_data()).xpath("//*[@id='products_grid']")[0]
        original = AbEcommerceStorefrontShop._get_additional_shop_values

        def without_shared_wishlist(controller, values, **kwargs):
            result = original(controller, values, **kwargs)
            result.pop("ab_shop_wishlist_product_ids")
            return result

        with patch.object(AbEcommerceStorefrontShop, "_get_additional_shop_values", without_shared_wishlist):
            fallback = html.fromstring(self.render().get_data()).xpath("//*[@id='products_grid']")[0]
        self.assertEqual(html.tostring(shared), html.tostring(fallback))

    def test_bounded_category_pages_match_native_order(self):
        page_size = self.website.shop_ppg or 21
        self.env["product.template"].create([
            {
                "name": f"Bounded catalog fixture {index:03d}",
                "type": "service", "sale_ok": True, "is_published": True,
                "website_id": self.website.id,
            }
            for index in range(page_size * 8 + 2)
        ])
        for base_path in ("/shop", "/shop/category"):
            first = self.render(path=base_path)
            native_first = self.render(path=base_path, query_string={"full_count": "1"})
            self.assertEqual(first.qcontext["products"].ids, native_first.qcontext["products"].ids)
            self.assertEqual(len(first.qcontext["products"]), page_size)
            self.assertEqual(len(first.qcontext["search_product"]), page_size * 4)
            self.assertEqual(first.qcontext["pager"]["pages"][-1]["num"], "5+")
            for page in (2, 3, 4, 5):
                current = self.render(page=page, path=f"{base_path}/page/{page}")
                native = self.render(
                    page=page, path=f"{base_path}/page/{page}", query_string={"full_count": "1"},
                )
                self.assertEqual(current.qcontext["products"].ids, native.qcontext["products"].ids)
                if page == 4:
                    self.assertEqual(len(current.qcontext["search_product"]), page_size * 7)
                    self.assertEqual(current.qcontext["pager"]["pages"][-1]["num"], "8+")
                if page == 5:
                    self.assertEqual(current.qcontext["pager"]["pages"][-1]["num"], "9+")

    def test_bounded_shop_does_not_filter_stock(self):
        with patch.object(
            AbEcommerceStorefrontShop, "_ab_storefront_available_products",
            side_effect=AssertionError("shop filtered stock"),
        ):
            response = self.render()
        self.assertTrue(response.qcontext["products"])

    def test_default_shop_reuses_price_range(self):
        self.env.ref("website_sale.filter_products_price").active = True
        with patch.object(
            AbEcommerceStorefrontShop, "_ab_storefront_available_price_range",
            return_value=(1.0, 100.0, [12] * 16),
        ) as calculate:
            response = self.render(path="/shop/category")
            shop_response = self.render(path="/shop")
            calculate.assert_called_once_with({})
        self.assertFalse(response.qcontext["ab_lazy_price_filter"])
        self.assertTrue(html.fromstring(response.get_data()).xpath("//*[@id='o_wsale_price_range_option']//input[@type='range']"))
        self.assertFalse(shop_response.qcontext["ab_lazy_price_filter"])
        self.assertTrue(html.fromstring(shop_response.get_data()).xpath("//*[@id='o_wsale_price_range_option']//input[@type='range']"))
        arabic = self.render(path="/shop/category", lang="ar_001")
        self.assertIn("نطاق السعر", arabic.get_data(as_text=True))
        fallback = self.render(path="/shop/category", params={"show_price_filter": "1"})
        self.assertFalse(fallback.qcontext["ab_lazy_price_filter"])

    def test_price_range_cache_expires(self):
        self.env.ref("website_sale.filter_products_price").active = True
        with patch("odoo.addons.ab_ecommerce_storefront.controllers.shop.monotonic", return_value=1000) as clock, patch.object(
            AbEcommerceStorefrontShop, "_ab_storefront_available_price_range",
            side_effect=[(1.0, 100.0, [12] * 16), (1.0, 200.0, [12] * 16)],
        ) as calculate:
            first = self.render(path="/shop")
            second = self.render(path="/shop")
            self.assertEqual(calculate.call_count, 1)
            self.assertEqual(first.qcontext["available_max_price"], second.qcontext["available_max_price"])
            clock.return_value = 4599
            self.render(path="/shop")
            self.assertEqual(calculate.call_count, 1)
            clock.return_value = 4601
            refreshed = self.render(path="/shop")
            self.assertEqual(calculate.call_count, 2)
            self.assertEqual(refreshed.qcontext["available_max_price"], 200.0)

    def test_price_range_endpoint_reuses_cached_values(self):
        self.env.ref("website_sale.filter_products_price").active = True
        with patch.object(
            AbEcommerceStorefrontShop, "_ab_storefront_available_price_range",
            return_value=(1.0, 100.0, [12] * 16),
        ) as calculate:
            response = self.render(price_range_mode="desktop")
            shop_response = self.render(price_range_mode="desktop", price_range_source="/shop")
            calculate.assert_called_once_with({})
        document = html.fromstring(response.get_data())
        self.assertTrue(document.xpath("//*[@id='o_wsale_price_range_option']//input[@type='range']"))
        shop_document = html.fromstring(shop_response.get_data())
        self.assertTrue(shop_document.xpath("//*[@id='o_wsale_price_range_option']//input[@type='range']"))
        self.assertIn("/shop", shop_document.xpath("//*[@id='o_wsale_price_range_option']//input/@data-url")[0])
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_ssr_and_live_batch_are_equivalent(self):
        response = self.render()
        document = html.fromstring(response.get_data())
        grid = document.xpath("//*[@id='products_grid']")[0]
        self.assertTrue(grid.xpath(".//input[@name='product_template_id']"))
        headers = {"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": grid.get("data-ab-catalog-scope")}
        partial = self.render(headers=headers)
        self.assertIn("no-store", partial.headers["Cache-Control"])
        fresh = html.fromstring(partial.get_json()["grid"])
        for expression in (".//input[@name='product_template_id']/@value", ".//*[contains(@class,'ab-storefront-product-price')]//text()"):
            self.assertEqual(grid.xpath(expression), fresh.xpath(expression))

    def test_only_static_content_is_omitted_on_cache_hit(self):
        document = html.fromstring(self.render().get_data())
        scope = document.xpath("//*[@id='products_grid']/@data-ab-catalog-scope")[0]
        keys = document.xpath("//*[@data-ab-catalog-key]/@data-ab-catalog-key")
        data = self.render(headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": scope, "X-Ab-Catalog-Known": ','.join(keys)}).get_json()
        grid = html.fromstring(data["grid"])
        self.assertEqual(len(keys), len(grid.xpath("//*[@data-ab-catalog-cached]")))
        self.assertTrue(grid.xpath("//*[contains(@class,'ab-storefront-sale-price')]/text()"))
        self.assertTrue(grid.xpath("//input[@name='csrf_token']/@value"))

    def test_partial_render_skips_regions_outside_the_grid(self):
        document = html.fromstring(self.render().get_data())
        self.assertTrue(document.xpath("//*[@id='products_grid_before']"))
        self.assertTrue(document.xpath("//*[@id='o_wsale_offcanvas']"))
        scope = document.xpath("//*[@id='products_grid']/@data-ab-catalog-scope")[0]
        with patch.object(
            type(self.public), "_ab_storefront_category_tree",
            side_effect=AssertionError("Partial response rendered category navigation"),
        ), patch.object(
            type(self.public), "_ab_storefront_header_need_menu",
            side_effect=AssertionError("Partial response rendered need filters"),
        ), patch.object(
            AbEcommerceStorefrontShop, "_ab_storefront_brands",
            side_effect=AssertionError("Partial response prepared unused brands"),
        ):
            response = self.render(headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": scope})
        grid = html.fromstring(response.get_json()["grid"])
        self.assertEqual(grid.get("id"), "products_grid")
        self.assertTrue(grid.xpath(".//input[@name='product_id']"))
        self.assertTrue(grid.xpath(".//*[@id='o_wsale_pager']//a"))

    def test_full_brand_filters_are_prepared_once_and_refreshed(self):
        brand = self.env["ab_product_company"].create({"name": "Catalog filter brand"})
        product = self.env["product.template"].create({
            "name": "Brand filter fixture", "type": "service", "sale_ok": True,
            "is_published": True, "website_id": self.website.id,
            "ab_sheet_brand_id": brand.id, "list_price": 100,
        })
        original = AbEcommerceStorefrontShop._ab_storefront_brands
        for language in ("en_US", "ar_001"):
            with patch.object(
                AbEcommerceStorefrontShop, "_ab_storefront_brands",
                autospec=True, side_effect=original,
            ) as prepare:
                response = self.render(params={"search": "Brand filter fixture"}, lang=language)
                prepare.assert_called_once()
            self.assertEqual(list(response.qcontext["ab_storefront_brands"]), [{"id": brand.id, "name": brand.name}])
            self.assertIn(brand.name, response.get_data(as_text=True))
            document = html.fromstring(response.get_data())
            grid = document.xpath("//*[@id='products_grid']")[0]
            with patch.object(
                AbEcommerceStorefrontShop, "_ab_storefront_brands",
                side_effect=AssertionError("Partial response prepared unused filtered brands"),
            ):
                partial = self.render(params={"search": "Brand filter fixture"}, lang=language, headers={
                    "X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": grid.get("data-ab-catalog-scope"),
                })
            self.assertEqual(html.tostring(grid, with_tail=False), html.tostring(html.fromstring(partial.get_json()["grid"]), with_tail=False))
        brand.name = "Renamed catalog filter brand"
        refreshed = self.render(params={"search": "Brand filter fixture"})
        self.assertEqual(list(refreshed.qcontext["ab_storefront_brands"]), [{"id": brand.id, "name": brand.name}])
        product.is_published = False
        hidden = self.render(params={"search": "Brand filter fixture"})
        self.assertFalse(hidden.qcontext["ab_storefront_brands"])

    def test_grid_capture_preserves_escaped_product_content(self):
        name = 'Grid capture fixture <script>alert(1)</script> "quoted" & text'
        self.env["product.template"].create({
            "name": name, "type": "service", "sale_ok": True, "is_published": True,
            "website_id": self.website.id, "list_price": 100,
        })
        for language in ("en_US", "ar_001"):
            params = {"search": "Grid capture fixture"}
            document = html.fromstring(self.render(params=params, lang=language).get_data())
            grid = document.xpath("//*[@id='products_grid']")[0]
            partial = self.render(params=params, lang=language, headers={
                "X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": grid.get("data-ab-catalog-scope"),
            })
            for rendered in (grid, html.fromstring(partial.get_json()["grid"])):
                self.assertFalse(rendered.xpath(".//script"))
                self.assertEqual("".join(rendered.xpath(".//h3[@data-ab-catalog-static='name']//a//text()")).strip(), name)
                self.assertEqual(rendered.xpath(".//a[@data-ab-catalog-static='media']/@title"), [name])

    def test_cached_grid_restores_exact_rendered_content(self):
        grid = html.fromstring(self.render().get_data()).xpath("//*[@id='products_grid']")[0]
        cached = {
            element.get("data-ab-catalog-key"): html.tostring(element, with_tail=False)
            for element in grid.xpath(".//*[@data-ab-catalog-key]")
        }
        response = self.render(headers={
            "X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": grid.get("data-ab-catalog-scope"),
            "X-Ab-Catalog-Known": ",".join(cached),
        })
        restored = html.fromstring(response.get_json()["grid"])
        placeholders = restored.xpath(".//*[@data-ab-catalog-cached]")
        self.assertEqual(len(placeholders), len(grid.xpath(".//*[@data-ab-catalog-key]")))
        for placeholder in placeholders:
            element = html.fromstring(cached[placeholder.get("data-ab-catalog-key")])
            element.tail = placeholder.tail
            placeholder.getparent().replace(placeholder, element)
        self.assertEqual(html.tostring(grid, with_tail=False), html.tostring(restored, with_tail=False))

    def test_partial_render_without_capture_requests_full_reload(self):
        document = html.fromstring(self.render().get_data())
        scope = document.xpath("//*[@id='products_grid']/@data-ab-catalog-scope")[0]
        original = Response._wrapped__.render

        def render_without_capture(response):
            response.qcontext.pop("ab_catalog_prepare_grid", None)
            return original(response)

        with patch.object(Response._wrapped__, "render", render_without_capture):
            response = self.render(headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": scope})
        self.assertEqual(response.get_json(), {"reload": True})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_forged_context_and_invalid_cache_headers(self):
        mismatch = self.render(headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": "another customer"})
        self.assertEqual(mismatch.get_json(), {"reload": True})
        invalid = self.render(headers={"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Known": "invalid"})
        self.assertEqual(invalid.status_code, 400)

    def test_pagination_and_offers_stay_live(self):
        self.env["product.template"].create([
            {
                "name": f"Pagination fixture {index:03d}",
                "type": "service", "sale_ok": True, "is_published": True,
                "website_id": self.website.id,
            }
            for index in range((self.website.shop_ppg or 21) + 1)
        ])
        first = html.fromstring(self.render().get_data())
        second = html.fromstring(self.render(page=2).get_data())
        expression = "//*[@id='products_grid']//input[@name='product_template_id']/@value"
        self.assertNotEqual(first.xpath(expression), second.xpath(expression))
        response = self.render(params={"deal": "discount"})
        self.assertEqual(response.status_code, 200)
        for product in response.qcontext["products"]:
            price = response.qcontext["get_product_prices"](product)
            self.assertTrue(price.get("ab_offer") or price.get("base_price", 0) > price["price_reduce"])

    def test_offers_navigation_opens_discount_filter_with_visible_selection(self):
        document = html.fromstring(self.render(params={"deal": "discount"}).get_data())
        links = document.xpath("//a[contains(@class, 'ab-storefront-offers-link')]/@href")
        self.assertEqual(len(links), 1)
        self.assertIn(links[0], ("/shop/category?deal=discount", "/en/shop/category?deal=discount"))
        choices = document.xpath("//*[@data-ab-deal]")
        self.assertEqual({choice.get("data-ab-deal") for choice in choices}, {"discount", "coupon", "today"})
        selected = next(choice for choice in choices if choice.get("data-ab-deal") == "discount")
        self.assertIn("active", selected.get("class").split())
        self.assertEqual(selected.get("aria-checked"), "true")
        self.assertNotIn("d-none", selected.getparent().get("class").split())
        self.assertFalse(document.xpath("//*[@data-ab-deal-clear]"))

    def test_today_deals_excludes_future_and_expired_offers(self):
        today = fields.Date.context_today(self.public)
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        products = self.env["product.template"].create([
            {
                "name": name, "type": "consu", "sale_ok": True,
                "is_published": True, "website_id": self.website.id, "list_price": 100,
            }
            for name in (
                "Today filter current", "Today filter future", "Today filter expired",
                "Today filter ongoing", "Today filter price",
            )
        ])
        for product, date_from, date_to in zip(
            products[:4],
            (today, tomorrow, yesterday, yesterday),
            (today, tomorrow, yesterday, tomorrow),
        ):
            self.env["ab_storefront_offer"].create({
                "name": product.name, "website_id": self.website.id,
                "product_id": product.product_variant_id.id, "offer_type": "gift",
                "date_from": date_from, "date_to": date_to,
            })
        pricelist = self.env.ref("ab_ecommerce_storefront.pricelist_storefront_standard")
        self.env["ab_storefront_offer"].create({
            "name": products[4].name, "website_id": self.website.id,
            "product_id": products[4].product_variant_id.id, "offer_type": "percent",
            "pricelist_id": pricelist.id, "percentage_rate": "20",
            "date_from": yesterday, "date_to": tomorrow,
        })
        response = self.render(params={
            "deal": "today", "search": "Today filter",
        }, pricelist_id=pricelist.id)
        shown = response.qcontext["products"]
        self.assertIn(products[0], shown)
        self.assertNotIn(products[1], shown)
        self.assertNotIn(products[2], shown)
        self.assertIn(products[3], shown)
        self.assertIn(products[4], shown)

    def test_discount_pages_reuse_prices_and_keep_live_request_boundaries(self):
        products = self.env["product.template"].create([
            {
                "name": f"Price reuse fixture {index:03d}", "type": "service",
                "sale_ok": True, "is_published": True, "website_id": self.website.id,
                "list_price": 100, "compare_list_price": 120,
            }
            for index in range((self.website.shop_ppg or 21) + 3)
        ])
        original = type(self.website)._ab_storefront_offer_details
        calls = []

        def offer_details(website, candidates):
            calls.append(candidates.ids)
            return original(website, candidates)

        params = {"search": "Price reuse fixture", "deal": "discount"}
        for language in ("en_US", "ar_001"):
            with patch.object(type(self.website), "_ab_storefront_offer_details", offer_details):
                response = self.render(params=params, lang=language)
            self.assertEqual(len(calls), 1)
            self.assertEqual(set(calls.pop()), set(products.ids))
            self.assertEqual(response.qcontext["search_count"], len(products))
            document = html.fromstring(response.get_data())
            scope = document.xpath("//*[@id='products_grid']/@data-ab-catalog-scope")[0]
            headers = {"X-Ab-Catalog-Page": "1", "X-Ab-Catalog-Scope": scope}
            with patch.object(type(self.website), "_ab_storefront_offer_details", offer_details):
                partial = self.render(params=params, lang=language, headers=headers)
            self.assertEqual(len(calls), 1)
            calls.clear()
            self.assertEqual(
                html.fromstring(partial.get_json()["grid"]).xpath("//input[@name='product_id']/@value"),
                document.xpath("//input[@name='product_id']/@value"),
            )
            shown = response.qcontext["products"][0]
            before = response.qcontext["get_product_prices"](shown)["price_reduce"]
            shown.with_env(self.env).list_price = 90 if before != 90 else 80
            refreshed = self.render(params=params, lang=language)
            after = refreshed.qcontext["get_product_prices"](shown)["price_reduce"]
            self.assertNotEqual(before, after)

    def test_catalog_price_reuse_is_cleared_on_failure(self):
        with MockRequest(self.public.env, website=self.public) as req:
            req.httprequest = EnvironBuilder(path="/shop/category").get_request()
            with patch.object(
                AbEcommerceStorefrontShop, "shop", side_effect=ValueError("catalog failure"),
            ), self.assertRaises(ValueError):
                AbStorefrontCatalog.shop.__wrapped__(AbStorefrontCatalog(), search="fixture")
            self.assertNotIn("ab_storefront_catalog_prices", req.httprequest.environ)

    def test_catalog_price_reuse_separates_pricelists_and_copies_results(self):
        product = self.env["product.template"].create({
            "name": "Scoped price fixture", "type": "service", "sale_ok": True,
            "is_published": True, "website_id": self.website.id, "list_price": 100,
        }).with_env(self.public.env)
        pricelist = self.env["product.pricelist"].create({
            "name": "Scoped catalog price", "currency_id": self.website.currency_id.id,
            "item_ids": [Command.create({
                "applied_on": "1_product", "product_tmpl_id": product.id,
                "compute_price": "fixed", "fixed_price": 50,
            })],
        })
        with MockRequest(self.public.env, website=self.public) as req:
            req.httprequest = EnvironBuilder(path="/shop/category").get_request()
            req.pricelist = self.env.ref(
                "ab_ecommerce_storefront.pricelist_storefront_standard",
            ).with_env(self.public.env)
            req.httprequest.environ["ab_storefront_catalog_prices"] = {}
            first = product._get_sales_prices(self.public)
            original_price = first[product.id]["price_reduce"]
            first[product.id]["price_reduce"] = -1
            first[product.id]["ab_offer"]["fixture"] = True
            repeated = product._get_sales_prices(self.public)
            self.assertEqual(repeated[product.id]["price_reduce"], original_price)
            self.assertNotIn("fixture", repeated[product.id]["ab_offer"])
            req.pricelist = pricelist.with_env(self.public.env)
            changed = product._get_sales_prices(self.public)
            self.assertNotEqual(changed[product.id]["price_reduce"], original_price)
            del req.httprequest.environ["ab_storefront_catalog_prices"]
            self.assertEqual(changed, product._get_sales_prices(self.public))

    def test_live_prices_are_not_cached_and_shop_cards_skip_stock(self):
        product = self.env["product.template"].create({
            "name": "Catalog freshness fixture", "sale_ok": True, "is_published": True,
            "website_id": self.website.id, "list_price": 17,
        })
        params = {"search": product.name}
        initial = html.fromstring(self.render(params=params).get_data(as_text=True))
        headers = {
            "X-Ab-Catalog-Page": "1",
            "X-Ab-Catalog-Scope": initial.xpath("//*[@id='products_grid']/@data-ab-catalog-scope")[0],
            "X-Ab-Catalog-Known": ','.join(initial.xpath("//*[@data-ab-catalog-key]/@data-ab-catalog-key")),
        }
        product.list_price = 29
        with patch.object(type(self.env["product.product"]), "_is_sold_out", side_effect=AssertionError("shop checked stock")):
            refreshed = html.fromstring(self.render(params=params, headers=headers).get_json()["grid"])
        price_path = "//*[contains(@class,'ab-storefront-sale-price')]//text()"
        self.assertNotEqual(initial.xpath(price_path), refreshed.xpath(price_path))
        self.assertFalse(refreshed.xpath("//*[contains(@class,'ab-storefront-product-card-unavailable')]"))
        self.assertTrue(refreshed.xpath("//input[@name='add_qty']"))

    def test_search_keeps_matching_product_and_full_category_navigation(self):
        product = self.env["product.template"].create({
            "name": "NOW ULTRA OMEGA-3 CAP", "sale_ok": True, "is_published": True,
            "website_id": self.website.id, "list_price": 2100,
        })
        with patch.object(AbEcommerceStorefrontShop, "_ab_storefront_available_products", side_effect=AssertionError("shop filtered stock")):
            response = self.render(params={"search": product.name})
            self.assertIn(product.id, response.qcontext["products"].ids)
            self.assertEqual(
                response.qcontext["categories"].ids,
                self.public._ab_storefront_categories(limit=None).ids,
            )
            filtered = self.render(params={"search": product.name, "include_oos": "0"})
            self.assertIn(product.id, filtered.qcontext["products"].ids)


@tagged("post_install", "-at_install")
class TestStorefrontCatalogBrowser(HttpCase):
    def test_background_refresh_releases_loading_state(self):
        self.browser_js('/ar/shop', """
            (async () => {
                const assert = (condition, message) => { if (!condition) throw new Error(message); };
                const now = Date.now;
                const fetchPage = window.fetch;
                let offset = 0;
                const requests = [];
                const wait = async (condition) => {
                    const end = now() + 25000;
                    while (!condition()) {
                        if (now() > end) throw new Error('Catalog refresh timeout');
                        await new Promise(resolve => setTimeout(resolve, 50));
                    }
                };
                const idle = () => !document.querySelector('#products_grid[inert], #products_grid[aria-busy="true"], #products_grid.ab-storefront-results-loading');
                window.fetch = (url, options) => {
                    if (!options?.headers?.['X-Ab-Catalog-Page']) return fetchPage(url, options);
                    return new Promise((resolve, reject) => {
                        requests.push({ resolve, reject, url, options });
                        options.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
                    });
                };
                Date.now = () => now() + offset;
                try {
                    const originalGrid = document.querySelector('#products_grid');
                    const originalUrl = location.href;
                    offset = 2000;
                    window.dispatchEvent(new Event('focus'));
                    assert(requests.length === 0, 'Fresh catalog was fetched again on focus');
                    offset = 31000;
                    document.dispatchEvent(new Event('visibilitychange'));
                    window.dispatchEvent(new Event('focus'));
                    await wait(() => requests.length === 1);
                    assert(!originalGrid.hasAttribute('inert'), 'Background refresh blocked the catalog');
                    assert(!originalGrid.classList.contains('ab-storefront-results-loading'), 'Background refresh displayed navigation progress');
                    requests[0].reject(new TypeError('Simulated offline background refresh'));
                    await wait(idle);
                    assert(location.href === originalUrl && originalGrid.isConnected, 'Background failure navigated away');
                    window.dispatchEvent(new Event('focus'));
                    assert(requests.length === 1, 'Failed refresh retried immediately');
                    offset = 62000;
                    window.dispatchEvent(new Event('focus'));
                    await wait(() => requests.length === 2);
                    const quantity = originalGrid.querySelector('[name="add_qty"]');
                    const productId = quantity?.closest('form').querySelector('[name="product_id"]').value;
                    if (quantity) quantity.value = '2';
                    const request = requests[1];
                    fetchPage(request.url, request.options).then(request.resolve, request.reject);
                    await wait(() => !originalGrid.isConnected && idle());
                    if (productId) {
                        const form = [...document.querySelectorAll('#products_grid form')].find(form => form.querySelector('[name="product_id"]')?.value === productId);
                        assert(form.querySelector('[name="add_qty"]').value === '2', 'Background refresh discarded an in-flight quantity edit');
                    }
                    const next = [...document.querySelectorAll('#o_wsale_pager a[href]')].find(link => /\\/page\\/2(?:\\?|$)/.test(link.href));
                    assert(next, 'Second page link missing');
                    next.click();
                    await wait(() => requests.length === 3);
                    assert(document.querySelector('#products_grid[inert]'), 'Foreground navigation did not lock its pending grid');
                    window.dispatchEvent(new Event('pagehide'));
                    await wait(idle);
                    assert(requests[2].options.signal.aborted, 'Leaving the page did not abort its request');
                    assert(location.href === originalUrl, 'Cancelled pagination changed history');
                    console.log('test successful');
                } finally {
                    Date.now = now;
                    window.fetch = fetchPage;
                }
            })().catch(error => console.error(error));
        """, ready="document.readyState === 'complete' && !!sessionStorage.getItem('ab_storefront_catalog_v1')", timeout=120)

    def test_pagination_reuses_static_data_and_refreshes_commerce(self):
        self.browser_js('/ar/shop', """
            (async () => {
                const assert = (condition, message) => { if (!condition) throw new Error(message); };
                const wait = async (condition) => {
                    const end = Date.now() + 25000;
                    while (!condition()) {
                        if (Date.now() > end) throw new Error('Catalog update timeout');
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                };
                const ids = () => [...document.querySelectorAll('#products_grid input[name="product_template_id"]')].map(input => input.value).join(',');
                const original = ids();
                const firstUrl = location.href;
                const navigationCount = performance.getEntriesByType('navigation').length;
                const seen = [];
                const fetchPage = window.fetch;
                window.fetch = async (...args) => {
                    const response = await fetchPage(...args);
                    if (args[1]?.headers?.['X-Ab-Catalog-Page']) {
                        seen.push(await response.clone().json());
                    }
                    return response;
                };
                const next = [...document.querySelectorAll('#o_wsale_pager a[href]')].find(link => /\\/page\\/2(?:\\?|$)/.test(link.href));
                assert(next, 'Second page link missing');
                next.click();
                await wait(() => ids() !== original && !document.querySelector('#products_grid[inert]'));
                assert(seen.length === 1, 'Pagination must use one batch request');
                assert(performance.getEntriesByType('navigation').length === navigationCount, 'Pagination reloaded document');
                history.back();
                await wait(() => location.href === firstUrl && ids() === original && !document.querySelector('#products_grid[inert]'));
                assert(seen.length === 2, 'Back navigation must revalidate once');
                assert(seen[1].grid.includes('data-ab-catalog-cached'), 'Visited static content was retransmitted');
                assert(!document.querySelector('[data-ab-catalog-cached]'), 'Cached static content was not restored');
                assert(document.querySelector('#products_grid .ab-storefront-sale-price')?.textContent.trim(), 'Fresh price missing');
                const saved = JSON.parse(sessionStorage.getItem('ab_storefront_catalog_v1'));
                assert(saved.entries.every(([, value]) => !value.includes('csrf_token') && !value.includes('ab-storefront-sale-price')), 'Commerce data entered static cache');
                const quantity = document.querySelector('#products_grid input[name="add_qty"]');
                const chosenProduct = quantity?.closest('form').querySelector('[name="product_id"]').value;
                if (quantity) quantity.value = '3';
                document.dispatchEvent(new CustomEvent('ab-storefront:commerce-context-changed'));
                await wait(() => seen.length === 3 && !document.querySelector('#products_grid[inert]'));
                if (chosenProduct) {
                    const card = [...document.querySelectorAll('#products_grid form')].find(form => form.querySelector('[name="product_id"]')?.value === chosenProduct);
                    assert(card.querySelector('[name="add_qty"]').value === '3', 'Refreshing commerce discarded the chosen quantity');
                    card.querySelector('[data-ab-card-quantity="increase"]').click();
                    assert(card.querySelector('[name="add_qty"]').value === '4', 'Product interactions were not restarted');
                }
                console.log('test successful');
            })().catch(error => { console.error(error); });
        """, ready="document.readyState === 'complete' && !!sessionStorage.getItem('ab_storefront_catalog_v1')", timeout=120)
