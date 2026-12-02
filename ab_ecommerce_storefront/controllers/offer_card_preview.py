from math import isfinite

from odoo import _, http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request


class StorefrontOfferCardPreview(http.Controller):
    def _number(self, value, minimum=0, maximum=1000000):
        try:
            number = float(value or 0)
        except (TypeError, ValueError) as error:
            raise ValidationError(_("Enter valid offer values to preview the card.")) from error
        if not isfinite(number) or number < minimum or number > maximum:
            raise ValidationError(_("Enter valid offer values to preview the card."))
        return number

    def _text(self, value, limit):
        if value is False or value is None:
            return ""
        if not isinstance(value, str) or len(value) > limit:
            raise ValidationError(_("Enter valid offer values to preview the card."))
        return value.strip()

    def _products(self, ids, website, limit=40):
        if not isinstance(ids, list) or len(ids) > limit or any(type(item) is not int or item <= 0 for item in ids):
            raise ValidationError(_("Enter valid offer values to preview the card."))
        unique_ids = list(dict.fromkeys(ids))
        products = request.env["product.product"].search([
            ("id", "in", unique_ids),
            ("company_id", "in", [False, website.company_id.id]),
            ("website_id", "in", [False, website.id]),
            ("sale_ok", "=", True),
        ])
        if len(products) != len(unique_ids):
            raise AccessError(_("This offer card is unavailable."))
        return products

    def _product_tiles(self, products, primary, website):
        return [{
            "id": item.id,
            "name": item.name,
            "image": website.image_url(item.product_tmpl_id, "image_128"),
            "url": item.product_tmpl_id._get_product_url(),
        } for item in products if item != primary]

    @http.route("/ab/storefront/offer/card-preview", type="jsonrpc", auth="user", website=True)
    def card_preview(self, draft=None):
        if not isinstance(draft, dict):
            raise ValidationError(_("Enter valid offer values to preview the card."))
        website = request.website
        if draft.get("website_id") not in (False, None, website.id) or website.company_id != request.env.company:
            raise AccessError(_("This offer card is unavailable."))
        offer_model = request.env["ab_storefront_offer"]
        offer_id = draft.get("offer_id")
        if offer_id:
            if type(offer_id) is not int or offer_id <= 0:
                raise AccessError(_("This offer card is unavailable."))
            saved_offer = offer_model.browse(offer_id).exists()
            if not saved_offer or saved_offer.website_id != website:
                raise AccessError(_("This offer card is unavailable."))
            saved_offer.check_access("write")
        else:
            offer_model.check_access("create")
        product_id = draft.get("product_id")
        if product_id in (False, None):
            product = request.env["product.product"]
        else:
            if type(product_id) is not int or product_id <= 0:
                raise ValidationError(_("Enter valid offer values to preview the card."))
            product = request.env["product.product"].browse(product_id).exists()
            if not product:
                raise AccessError(_("This offer card is unavailable."))
            product.check_access("read")
            if (
                product.company_id and product.company_id != website.company_id
                or product.website_id and product.website_id != website
                or not product.sale_ok
            ):
                raise AccessError(_("This offer card is unavailable."))
        offer_type = draft.get("offer_type") or "gift"
        if offer_type not in ("gift", "second_half", "mix_discount", "sheet", "price", "percent", "amount"):
            raise ValidationError(_("Enter valid offer values to preview the card."))
        mode = draft.get("second_item_mode") if draft.get("second_item_mode") in ("same", "choice") else "same"
        offer = offer_model.new({
            "name": self._text(draft.get("name"), 160) or _("Offer"),
            "website_id": website.id,
            "product_id": product.id if product else False,
            "offer_type": offer_type,
            "second_item_mode": mode,
            "buy_qty": int(self._number(draft.get("buy_qty") or 1, 1, 1000)),
            "gift_qty": int(self._number(draft.get("gift_qty") or 1, 1, 1000)),
            "second_discount_rate": str(int(self._number(draft.get("second_discount_rate") or 50, 0, 100))),
            "sheet_group_qty": int(self._number(draft.get("sheet_group_qty") or 2, 1, 1000)),
            "sheet_discount_qty": int(self._number(draft.get("sheet_discount_qty") or 1, 1, 1000)),
            "sheet_rate": self._number(draft.get("sheet_rate") or 10, 0, 100),
            "sheet_fixed_price": self._number(draft.get("sheet_fixed_price")),
            "card_badge_text": self._text(draft.get("card_badge_text"), 100),
            "card_summary_text": self._text(draft.get("card_summary_text"), 200),
            "card_description": self._text(draft.get("card_description"), 2000),
            "card_button_text": self._text(draft.get("card_button_text"), 100),
        })
        offer._compute_order_policy()
        if not product:
            html = request.env["ir.ui.view"]._render_template("ab_ecommerce_storefront.offer_card_preview_page", {
                "website": website,
                "product": False,
                "ab_preview_badge": offer.card_badge_text or offer.name,
                "ab_preview_button": offer.card_button_text or _("Get this offer"),
                "ab_preview_summary": offer._storefront_card_summary() if offer_type in ("mix_discount", "sheet") else False,
                "ab_preview_description": offer._storefront_card_description(),
            })
            return str(html)
        template = product.product_tmpl_id.with_context(website_id=website.id, bin_size=True)
        price = dict(template._get_sales_prices(website)[template.id])
        primary_price = price.get("base_price", price["price_reduce"])
        offer_details = {
            "offer_id": offer_id or 0,
            "primary_product_id": product.id,
            "badge_text": offer.card_badge_text,
            "button_text": offer.card_button_text,
        }
        if offer_type in ("gift", "second_half"):
            benefit_products = self._products(draft.get("second_product_ids") or [], website) if mode == "choice" else product
            tiles = self._product_tiles(benefit_products, product, website) if mode == "choice" else []
            offer_details.update({
                "bundle_offer": True,
                "offer_type": offer_type,
                "second_item_mode": mode,
                "buy_qty": offer.buy_qty if offer_type == "gift" else 1,
                "free_qty": offer.gift_qty if offer_type == "gift" else 0,
                "second_half": offer_type == "second_half",
                "discount_rate": float(offer.second_discount_rate),
                "description": offer._storefront_card_description(),
                "benefit_products": tiles[:4],
                "benefit_product_count": len(tiles),
            })
        elif offer_type in ("mix_discount", "sheet"):
            ids = draft.get("collection_product_ids") if offer_type == "mix_discount" else draft.get("second_product_ids")
            products = self._products(ids or [], website)
            offer_details.update({
                "bundle_offer": True,
                "collection_offer": True,
                "collection_products": self._product_tiles(products, product, website),
                "second_item_mode": "group",
                "offer_type": offer_type,
                "buy_qty": 1,
                "free_qty": 0,
                "summary": offer._storefront_card_summary(),
                "description": offer._storefront_card_description(),
            })
            if offer_type == "sheet":
                offer_details["sheet_offers"] = [offer.card_badge_text or offer.name]
        elif not draft.get("use_odoo_promotion"):
            if offer_type == "price":
                related = self._products(draft.get("second_product_ids") or [], website, limit=200)
                tiles = self._product_tiles(related, product, website)
                if tiles:
                    offer_details["related_price_products"] = tiles[:3]
                    offer_details["related_price_count"] = len(tiles)
                price["base_price"] = primary_price if tiles else self._number(draft.get("price_before")) or primary_price
                if draft.get("price_discount_mode") == "percent":
                    rate = self._number(draft.get("price_rate"), 0, 100)
                    price["price_reduce"] = primary_price * (1 - rate / 100)
                else:
                    fixed_price = self._number(draft.get("price_after")) or price["price_reduce"]
                    price["price_reduce"] = min(fixed_price, primary_price) if tiles else fixed_price
            elif offer_type == "percent":
                rate = self._number(draft.get("percentage_rate"), 0, 100)
                price["base_price"] = primary_price
                price["price_reduce"] = primary_price * (1 - rate / 100)
            else:
                amount = draft.get("custom_amount_discount") if draft.get("amount_discount") == "custom" else draft.get("amount_discount")
                price["base_price"] = primary_price
                price["price_reduce"] = max(0, primary_price - self._number(amount))
        price["ab_offer"] = offer_details
        html = request.env["ir.ui.view"]._render_template("ab_ecommerce_storefront.offer_card_preview_page", {
            "website": website,
            "product": template,
            "ab_card_variants": {template.id: product},
            "ab_card_prices": {template.id: price},
            "ab_card_is_wishlisted_override": False,
            "ab_card_history_actions": False,
        })
        return str(html)
