import hashlib
import re

from lxml import etree, html
from markupsafe import Markup

from odoo import http
from odoo.http import request
from odoo.addons.website.controllers.main import QueryURL

from .shop import AbEcommerceStorefrontShop


class AbStorefrontCatalog(AbEcommerceStorefrontShop):
    @http.route("/ab/storefront/catalog/price-range", type="http", auth="public", website=True, methods=["GET"], readonly=True)
    def ab_storefront_catalog_price_range(self, mode="desktop", source="/shop/category"):
        if mode not in ("desktop", "mobile") or not isinstance(source, str) or not request.website.has_ecommerce_access():
            return request.not_found()
        source_match = re.fullmatch(
            r"(?P<language>/[a-z]{2}(?:_[A-Z]{2}|_[0-9]{3})?)?/shop(?P<category>/category)?(?:/page/[1-9][0-9]*)?",
            source,
        )
        if not source_match:
            return request.not_found()
        if not request.website.is_view_active("website_sale.filter_products_price"):
            return request.not_found()
        available_min_price, available_max_price, histogram = self._ab_storefront_cached_price_range()
        response = request.render("website_sale.filter_products_price", {
            "website": request.website,
            "keep": QueryURL(
                (source_match.group("language") or "") + "/shop" + (source_match.group("category") or "")
            ),
            "available_min_price": available_min_price,
            "available_max_price": available_max_price,
            "min_price": available_min_price,
            "max_price": available_max_price,
            "ab_price_histogram": histogram,
            "ab_lazy_price_filter": False,
            "is_sidebar_collapsible": True,
            "isOffcanvas": mode == "mobile",
            "_classes": "o_wsale_offcanvas_title accordion accordion-flush px-4" if mode == "mobile" else "accordion accordion-flush",
            "_classes_title": "ms-n1 pt-3 pb-2" if mode == "mobile" else "",
            "_classes_input": "",
        })
        response.headers["Cache-Control"] = "private, no-store"
        return response

    def _ab_catalog_scope(self):
        website = request.website
        cart = request.cart
        scope = (
            request.env.cr.dbname, website.id, website.company_id.id,
            website.warehouse_id.id, request.env.uid, request.env.lang,
            request.pricelist.id, request.fiscal_position.id,
            cart.partner_shipping_id.id if cart else False,
            cart.warehouse_id.id if cart else False,
        )
        return hashlib.sha256(repr(scope).encode()).hexdigest()

    @http.route()
    def shop(self, page=0, category=None, search='', min_price=0.0, max_price=0.0, tags='', **post):
        path = request.httprequest.path
        bounded = bool(re.fullmatch(
            r"(?:/[a-z]{2}(?:_[A-Z]{2}|_[0-9]{3})?)?/shop(?:/category)?(?:/page/[1-9][0-9]*)?",
            path,
        )) and not (
            request.httprequest.args or category or search or min_price or max_price or tags or post
        )
        partial = request.httprequest.headers.get("X-Ab-Catalog-Page") == "1"
        known_header = request.httprequest.headers.get("X-Ab-Catalog-Known", "")
        if partial and (
            len(known_header) > 5000
            or not re.fullmatch(r"(?:[a-f0-9]{24}(?:,[a-f0-9]{24})*)?", known_header)
        ):
            return request.make_json_response({"reload": True}, status=400)
        environ = request.httprequest.environ
        if bounded:
            environ["ab_storefront_bounded_catalog"] = True
            environ["ab_storefront_cached_price"] = request.website.is_view_active(
                "website_sale.filter_products_price"
            )
        try:
            environ["ab_storefront_catalog_prices"] = {}
            response = super().shop(
                page=page, category=category, search=search, min_price=min_price,
                max_price=max_price, tags=tags, **post,
            )
        finally:
            environ.pop("ab_storefront_catalog_prices", None)
            more_pages = environ.pop("ab_storefront_bounded_more", False)
            environ.pop("ab_storefront_bounded_catalog", None)
            environ.pop("ab_storefront_cached_price", None)
        if not getattr(response, "qcontext", None) or response.status_code != 200:
            return response
        if bounded and more_pages:
            last_page = response.qcontext["pager"]["pages"][-1]
            last_page["num"] = f"{last_page['num']}+"
        scope = self._ab_catalog_scope()
        if partial and request.httprequest.headers.get("X-Ab-Catalog-Scope") != scope:
            return request.make_json_response(
                {"reload": True}, headers={"Cache-Control": "private, no-store"},
            )
        known = set(known_header.split(',')) if partial else set()

        def decorate_grid(grid):
            grid.set("data-ab-catalog-scope", scope)
            for element in grid.xpath(".//*[@data-ab-catalog-static]"):
                key = hashlib.sha256(etree.tostring(element, method="html", with_tail=False)).hexdigest()[:24]
                element.set("data-ab-catalog-key", key)
                if key in known:
                    for child in list(element):
                        element.remove(child)
                    element.text = None
                    element.set("data-ab-catalog-cached", "1")

        if partial:
            rendered_grid = {}

            def prepare_grid(content):
                grid = html.fromstring(str(content))
                decorate_grid(grid)
                rendered_grid["html"] = Markup(etree.tostring(grid, method="html", encoding="unicode", with_tail=False))
                return rendered_grid["html"]

            response.qcontext["ab_catalog_prepare_grid"] = prepare_grid
            response.template = "ab_ecommerce_storefront.catalog_page"
        response.flatten()
        if partial:
            return request.make_json_response({
                "scope": scope,
                "grid": rendered_grid["html"],
            } if rendered_grid else {"reload": True}, headers={"Cache-Control": "private, no-store", "Vary": "X-Ab-Catalog-Page"})
        document = html.fromstring(response.get_data(as_text=True))
        grids = document.xpath("//*[@id='products_grid']")
        if not grids:
            return response
        decorate_grid(grids[0])
        response.set_data(etree.tostring(document, method="html", encoding="unicode", doctype="<!DOCTYPE html>"))
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Vary"] = ", ".join(filter(None, (response.headers.get("Vary"), "X-Ab-Catalog-Page")))
        return response
