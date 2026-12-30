from math import ceil, floor

from markupsafe import Markup
from werkzeug.urls import url_encode

from odoo import Command, _, _lt, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.http import request


_CATEGORY_LABELS = {
    "medications": _lt("Medications"),
    "medicines": _lt("Medicines"),
    "pain relief": _lt("Pain Relief"),
    "digestive health": _lt("Digestive Health"),
    "respiratory care": _lt("Respiratory Care"),
    "allergy care": _lt("Allergy Care"),
    "brain & nervous system": _lt("Brain & Nervous System"),
    "heart & circulation": _lt("Heart & Circulation"),
    "hormones": _lt("Hormones"),
    "infections": _lt("Infections"),
    "kidney & urinary care": _lt("Kidney & Urinary Care"),
    "eye care medicines": _lt("Eye Care Medicines"),
    "ear care": _lt("Ear Care"),
    "mouth & throat": _lt("Mouth & Throat"),
    "skin medicines": _lt("Skin Medicines"),
    "women's health": _lt("Women's Health"),
    "men's health": _lt("Men's Health"),
    "specialty medicines": _lt("Specialty Medicines"),
    "vitamins": _lt("Vitamins"),
    "vitamins & supplements": _lt("Vitamins & Supplements"),
    "multivitamins": _lt("Multivitamins"),
    "minerals": _lt("Minerals"),
    "kids vitamins": _lt("Kids Vitamins"),
    "pregnancy supplements": _lt("Pregnancy Supplements"),
    "omega & eye supplements": _lt("Omega & Eye Supplements"),
    "beauty supplements": _lt("Beauty Supplements"),
    "weight management": _lt("Weight Management"),
    "herbal products": _lt("Herbal Products"),
    "personal care": _lt("Personal Care"),
    "bath & shower": _lt("Bath & Shower"),
    "oral care": _lt("Oral Care"),
    "deodorants": _lt("Deodorants"),
    "feminine care": _lt("Feminine Care"),
    "men's grooming": _lt("Men's Grooming"),
    "hair removal": _lt("Hair Removal"),
    "hygiene & household": _lt("Hygiene & Household"),
    "first aid": _lt("First Aid"),
    "health devices": _lt("Health Devices"),
    "health devices & supplies": _lt("Health Devices & Supplies"),
    "diagnostics": _lt("Diagnostics"),
    "patient care": _lt("Patient Care"),
    "mobility aids": _lt("Mobility Aids"),
    "orthopedics & supports": _lt("Orthopedics & Supports"),
    "wound care": _lt("Wound Care"),
    "fitness & sport": _lt("Fitness & Sport"),
    "beauty": _lt("Beauty"),
    "beauty & skin care": _lt("Beauty & Skin Care"),
    "face care": _lt("Face Care"),
    "body care": _lt("Body Care"),
    "sun care": _lt("Sun Care"),
    "hair care": _lt("Hair Care"),
    "skin treatment": _lt("Skin Treatment"),
    "makeup & nails": _lt("Makeup & Nails"),
    "perfumes": _lt("Perfumes"),
    "baby care": _lt("Baby Care"),
    "mother & baby": _lt("Mother & Baby"),
    "baby diapers & wipes": _lt("Baby Diapers & Wipes"),
    "baby feeding": _lt("Baby Feeding"),
    "baby nutrition": _lt("Baby Nutrition"),
    "baby toiletries": _lt("Baby Toiletries"),
    "baby accessories": _lt("Baby Accessories"),
    "mom care": _lt("Mom Care"),
    "wellness": _lt("Wellness"),
    "everyday essentials": _lt("Everyday Essentials"),
}

_CATEGORY_ICON_RULES = (
    (("first aid",), "fa-plus-square", "orange"),
    (("health device", "medical device", "equipment"), "fa-stethoscope", "blue"),
    (("medication", "medicine", "drug", "pharmacy"), "fa-medkit", "green"),
    (("vitamin", "supplement"), "fa-flask", "orange"),
    (("baby", "child"), "fa-child", "blue"),
    (("personal care", "beauty", "cosmetic"), "fa-heart", "orange"),
    (("wellness", "health"), "fa-leaf", "green"),
)

_CATEGORY_ICON_FALLBACKS = (
    ("fa-medkit", "green"),
    ("fa-heartbeat", "orange"),
    ("fa-leaf", "blue"),
)

_HEADER_NEED_MENU = (
    ('acne_treatment', _lt("Acne treatment"), "fa-medkit", "green"),
    ('skin_brightening', _lt("Skin brightening and tone correction"), "fa-sun-o", "orange"),
    ('dry_skin_hydration', _lt("Dry skin hydration"), "fa-tint", "blue"),
    ('hair_loss_treatment', _lt("Hair loss treatment"), "fa-leaf", "green"),
    ('dandruff_control', _lt("Dandruff control"), "fa-shield", "blue"),
    ('sun_protection', _lt("Sun protection"), "fa-sun-o", "orange"),
    ('anti_aging', _lt("Anti-aging and wrinkle care"), "fa-heart", "orange"),
    ('immune_support', _lt("Immune support"), "fa-plus-square", "green"),
    ('energy_vitality', _lt("Energy and vitality"), "fa-bolt", "orange"),
    ('sensitive_skin', _lt("Sensitive skin care"), "fa-heart-o", "blue"),
)


class Website(models.Model):
    _inherit = "website"

    @api.model
    def is_view_active(self, key):
        if (
            key == "website_sale.filter_products_price"
            and request
            and request.httprequest.environ.get("ab_storefront_cached_price")
        ):
            return False
        return super().is_view_active(key)

    def _get_and_cache_current_cart(self):
        cart = super()._get_and_cache_current_cart()
        if cart and not request.env.cr.readonly:
            taxed_lines = cart.order_line.filtered("tax_ids")
            if taxed_lines:
                taxed_lines.write({"tax_ids": [Command.clear()]})
        return cart

    def _control_third_party_trackers_in_html(self, html):
        return Markup(html or "")

    @staticmethod
    def _ab_storefront_category_source_name(category):
        category.ensure_one()
        return (category.with_context(lang=False).name or category.name or "").strip()

    def _ab_storefront_category_label(self, category):
        """Return a translated label for the initial storefront categories.

        User-maintained record translations still take precedence.  The fallback
        labels cover the initial categories, which were created without XML IDs
        and therefore cannot receive portable record translations from a PO file.
        """
        self.ensure_one()
        category.ensure_one()
        source_name = self._ab_storefront_category_source_name(category)
        translated_name = (category.name or "").strip()
        if translated_name and translated_name != source_name:
            return translated_name
        label = _CATEGORY_LABELS.get(source_name.casefold())
        return self.env._(label) if label else translated_name or source_name

    def _ab_storefront_category_presentation(self, category):
        self.ensure_one()
        category.ensure_one()
        source_name = self._ab_storefront_category_source_name(category).casefold()
        for keywords, icon, tone in _CATEGORY_ICON_RULES:
            if any(keyword in source_name for keyword in keywords):
                return {"icon": icon, "tone": tone}
        fallback_index = (category.id - 1) % len(_CATEGORY_ICON_FALLBACKS)
        icon, tone = _CATEGORY_ICON_FALLBACKS[fallback_index]
        return {"icon": icon, "tone": tone}

    def _ab_storefront_categories(self, limit=8):
        self.ensure_one()
        categories = self.env["product.public.category"].with_context(bin_size=True)
        if (
            self.env.context.get("website_id") == self.id
            and self.env.context.get("active_test", True)
            and not self.env.su
            and self.env.user == self.user_id
            and categories._order == "sequence, name, id"
            and (limit is None or limit >= 0)
        ):
            root_ids = [
                category_id for category_id, parent_id, published, *_details
                in self._ab_storefront_category_rows()
                if not parent_id and published
            ]
            return categories.browse(root_ids[:limit or None])
        domain = self.website_domain() & fields.Domain("parent_id", "=", False)
        domain &= fields.Domain("has_published_products", "=", True)
        return categories.search(
            domain,
            order="sequence, name, id",
            limit=limit,
        )

    def _ab_storefront_header_nav_labels(self):
        self.ensure_one()
        return {
            "home": self.env._("Home"),
            "offers": self.env._("Offers"),
            "offers_aria": self.env._("Offers and discounts"),
            "prescription": self.env._("Order by prescription"),
            "account": self.env._("My account"),
            "signin": self.env._("Sign in"),
            "wishlist": self.env._("Wishlist"),
            "track_order": self.env._("Track order"),
            "your_orders": self.env._("Your orders"),
            "store": self.env._("Store navigation"),
            "category": self.env._("Shop by Category"),
            "need": self.env._("Shop by Need"),
        }

    def _ab_storefront_location_label(self, location_name=False):
        self.ensure_one()
        if location_name:
            return self.env._("Deliver to %s") % location_name
        return self.env._("Your current area")

    def _ab_storefront_header_category_menu(self):
        self.ensure_one()
        menu = []
        for category in self._ab_storefront_categories(limit=8):
            presentation = self._ab_storefront_category_presentation(category)
            menu.append({
                "label": self._ab_storefront_category_label(category),
                "href": "/shop/category/%s" % self.env["ir.http"]._slug(category),
                "icon": presentation["icon"],
                "tone": presentation["tone"],
            })
        return menu

    def _ab_storefront_header_need_menu(self):
        self.ensure_one()
        return [
            {
                "key": key,
                "label": self.env._(label),
                "href": "/shop?%s" % url_encode({
                    "need": key,
                }),
                "icon": icon,
                "tone": tone,
            }
            for key, label, icon, tone in _HEADER_NEED_MENU
        ]

    def _ab_storefront_is_first_cart_addition(self):
        self.ensure_one()
        if self.is_public_user():
            return False
        partner = self.env.user.partner_id
        if partner.ab_storefront_has_cart_history:
            return False
        prior_line = self.env["sale.order.line"].sudo().search([
            ("order_id.partner_id", "=", partner.id),
            ("order_id.website_id", "=", self.id),
            ("product_id", "!=", False),
            ("display_type", "=", False),
        ], limit=1)
        return not prior_line

    def _ab_storefront_is_first_wishlist_addition(self):
        self.ensure_one()
        if self.is_public_user():
            return False
        partner = self.env.user.partner_id
        if partner.ab_storefront_has_wishlist_history:
            return False
        prior_wish = self.env["product.wishlist"].with_context(active_test=False).sudo().search([
            ("partner_id", "=", partner.id),
            ("website_id", "=", self.id),
        ], limit=1)
        return not prior_wish

    def _ab_storefront_home_catalog(self, product_limit=8, category_limit=8, offers_offset=0, public_preview=False):
        self.ensure_one()
        user = self.env.user
        if not user.has_group("base.group_system") and user.has_group("ab_ecommerce_storefront.group_staff_homepage"):
            operations = self.env["ab_ecommerce_staff_user_wizard"]._operation_groups()
            selected = user.all_group_ids & operations
            if selected == self.env.ref("ab_ecommerce_storefront.group_staff_homepage"):
                public_website = self.with_user(self.user_id).with_context(
                    allowed_company_ids=self.company_id.ids,
                )
                return public_website._ab_storefront_home_catalog(
                    product_limit=product_limit, category_limit=category_limit, offers_offset=offers_offset,
                    public_preview=True,
                )
        categories = self._ab_storefront_categories(limit=category_limit)
        candidate_limit = max(product_limit * 8, 32)
        candidates = self.env["product.template"].with_context(bin_size=True).search(
            self.sale_product_domain(),
            order="website_sequence, id DESC",
            limit=candidate_limit,
        )
        best_sellers = self._ab_storefront_best_sellers(limit=product_limit)
        prices = best_sellers._get_sales_prices(self)
        offers, offer_prices, has_more_offers = self._ab_storefront_offer_catalog(
            product_limit, offers_offset
        )
        prices.update(offer_prices)
        displayed_products = best_sellers | offers
        category_products = self._ab_storefront_category_products(categories, candidates)
        variant_ids = [
            product._get_first_possible_variant_id()
            for product in displayed_products
        ]
        variants = self.env["product.product"].sudo().browse([
            variant_id
            for variant_id in variant_ids
            if variant_id
        ])
        variants_by_template = {
            variant.product_tmpl_id.id: variant
            for variant in variants
        }
        wishlist_product_ids = set() if public_preview else set(
            self.env["product.wishlist"].current().product_id.ids
        )
        return {
            "categories": categories,
            "category_products": category_products,
            "products": best_sellers,
            "best_sellers": best_sellers,
            "offers": offers,
            "has_more_offers": has_more_offers,
            "prices": prices,
            "variants": variants_by_template,
            "offer_product_ids": set(offers.ids),
            "wishlist_product_ids": wishlist_product_ids,
        }

    def _ab_storefront_best_sellers(self, limit=8):
        self.ensure_one()
        products = self.env["product.template"].with_context(bin_size=True)
        if limit <= 0:
            return products
        product_domain = (
            self.website_domain()
            & Domain("active", "=", True)
            & Domain("sale_ok", "=", True)
            & Domain("is_published", "=", True)
            & Domain("company_id", "in", [False, self.company_id.id])
            & Domain("service_tracking", "in", products._get_saleable_tracking_types())
        )
        sales = self.env["sale.report"].sudo()._read_group(
            Domain("website_id", "=", self.id)
            & Domain("company_id", "=", self.company_id.id)
            & Domain("state", "=", "sale")
            & Domain("product_tmpl_id", "any", product_domain),
            ["product_tmpl_id"],
            ["product_uom_qty:sum"],
            having=Domain("product_uom_qty:sum", ">", 0),
            order="product_uom_qty:sum DESC, product_tmpl_id",
            limit=limit,
        )
        product_ids = [product.id for product, quantity in sales]
        available_products = products.search(
            product_domain & Domain("id", "in", product_ids)
        )
        rank = {product_id: index for index, product_id in enumerate(product_ids)}
        return available_products.sorted(lambda product: rank[product.id])

    def _ab_storefront_category_products(self, categories, candidates=None):
        self.ensure_one()
        if candidates is None:
            candidates = self.env["product.template"].with_context(bin_size=True).search(
                self.website_domain()
                & Domain("sale_ok", "=", True)
                & Domain("is_published", "=", True)
                & Domain("company_id", "in", [False, self.company_id.id])
                & Domain("service_tracking", "in", self.env["product.template"]._get_saleable_tracking_types()),
                order="website_sequence, id DESC", limit=32,
            )
        category_ids = set(categories.ids)
        products = {}
        for product in candidates:
            for category in product.public_categ_ids.parents_and_self:
                if category.id in category_ids and category.id not in products:
                    products[category.id] = product
        return products

    def _ab_storefront_offer_catalog(self, limit=8, offset=0):
        self.ensure_one()
        products = self.env["product.template"].with_context(bin_size=True)
        domain = Domain.AND([self.sale_product_domain(), self._ab_storefront_offer_candidate_domain()])
        today = fields.Date.context_today(self)
        configured_offers = self.env["ab_storefront_offer"].sudo().search(
            Domain("website_id", "=", self.id)
            & Domain("company_id", "=", self.company_id.id)
            & Domain("active", "=", True)
            & (
                Domain("use_odoo_promotion", "=", True)
                | (
                    (Domain("date_from", "=", False) | Domain("date_from", "<=", today))
                    & (Domain("date_to", "=", False) | Domain("date_to", ">=", today))
                )
            ),
            order="sequence, id",
        )
        priority_ids = list(dict.fromkeys(
            product.product_tmpl_id.id
            for offer in configured_offers
            for product in offer._qualifying_products()
        ))
        priority_order = {product_id: index for index, product_id in enumerate(priority_ids)}
        priority_products = products.search(domain & Domain("id", "in", priority_ids)).sorted(
            key=lambda product: priority_order[product.id]
        )
        domain &= Domain("id", "not in", priority_ids)
        offers = products.browse()
        prices = {}
        position = 0
        while len(offers) <= offset + limit:
            if priority_products:
                candidates = priority_products[:128]
                priority_products = priority_products[128:]
            else:
                candidates = products.search(
                    domain, order="website_sequence, id DESC",
                    offset=position, limit=128,
                )
                position += len(candidates)
            if not candidates:
                break
            batch_prices = candidates._get_sales_prices(self)
            offers |= candidates.filtered(
                lambda product: batch_prices[product.id].get("ab_offer")
                or batch_prices[product.id].get("base_price", 0)
                > batch_prices[product.id]["price_reduce"]
            )
            prices.update(batch_prices)
        displayed = offers[offset:offset + limit]
        return displayed, {product.id: prices[product.id] for product in displayed}, len(offers) > offset + limit

    def _ab_direct_sheet_offers(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        domain = Domain([
            ("website_id", "=", self.id), ("company_id", "=", self.company_id.id),
            ("offer_type", "=", "sheet"), ("active", "=", True),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ])
        try:
            pricelist = getattr(request, "pricelist", False)
        except RuntimeError:
            pricelist = False
        if (pricelist.currency_id if pricelist else self.currency_id) != self.env.ref("base.EGP"):
            domain &= Domain("sheet_fixed_price", "=", 0)
        excluded = self.env["ab_storefront_offer"]._unavailable_for_customer(self, self.env.user.partner_id)
        domain &= Domain("id", "not in", excluded.ids)
        return self.env["ab_storefront_offer"].sudo().search(domain)

    def _ab_storefront_offer_candidate_domain(self):
        domains = [Domain("compare_list_price", ">", 0)]
        programs = self.env["loyalty.program"].sudo().search(self._ab_storefront_offer_program_domain())
        bundle_offers = programs.ab_storefront_offer_id.filtered(
            lambda offer: offer.active and offer.offer_type in ("gift", "second_half", "mix_discount")
        )
        bundle_offers |= self._ab_direct_sheet_offers()
        if bundle_offers:
            qualifying_products = self.env["product.product"]
            for offer in bundle_offers:
                qualifying_products |= offer._qualifying_products()
            domains.append(Domain("product_variant_ids", "in", qualifying_products.ids))
        for program in programs:
            if program.limit_usage and program.total_order_count >= program.max_usage:
                continue
            rewards = program.reward_ids.filtered("active")
            if len(rewards) != 1:
                continue
            reward = rewards
            if reward.reward_type == "product":
                reward_domain = Domain("product_variant_ids", "in", reward.reward_product_ids.ids)
            elif program.ab_sheet_key:
                reward_domain = Domain("product_variant_ids", "in", reward.discount_product_ids.ids)
            elif reward.discount_applicability == "specific":
                reward_domain = Domain("product_variant_ids", "any", reward._get_discount_product_domain())
            else:
                continue
            for rule in program.rule_ids.filtered(lambda rule: rule.active and rule.mode == "auto"):
                domains.append(reward_domain & Domain("product_variant_ids", "any", rule._get_valid_product_domain()))
        pricelist = getattr(request, "pricelist", False) if request else False
        now = fields.Datetime.now()
        if pricelist:
            for item in pricelist.sudo().item_ids:
                if (
                    not item._show_discount_on_shop() or item.min_quantity > 1
                    or (item.date_start and item.date_start > now)
                    or (item.date_end and item.date_end < now)
                ):
                    continue
                if item.product_id:
                    domains.append(Domain("product_variant_ids", "in", item.product_id.ids))
                elif item.product_tmpl_id:
                    domains.append(Domain("id", "in", item.product_tmpl_id.ids))
                elif item.categ_id:
                    domains.append(Domain("categ_id", "child_of", item.categ_id.ids))
                else:
                    return Domain.TRUE
        return Domain.OR(domains)

    def _ab_storefront_offer_details(self, candidates):
        self.ensure_one()
        if not candidates:
            return {}

        programs = self.env["loyalty.program"].sudo().search(
            self._ab_storefront_offer_program_domain()
        )
        rules = programs.rule_ids.filtered(lambda rule: rule.active and rule.mode == "auto")
        rules.product_ids.fetch(["active"])
        rewards = programs.reward_ids.filtered("active")
        rewards.discount_product_ids.fetch(["active"])
        rewards.reward_product_ids.fetch(["active"])
        candidate_variants = candidates.product_variant_ids
        details = {}
        sheet_offers = {}
        linked_discounts = {}
        linked_offers = self.env["ab_storefront_offer"].sudo().search([
            ("website_id", "=", self.id), ("company_id", "=", self.company_id.id),
            ("active", "=", True), ("use_odoo_promotion", "=", True),
            ("offer_type", "=", "price"), ("program_id", "in", programs.ids),
            ("product_id", "in", candidate_variants.ids),
        ])
        for linked_offer in linked_offers:
            try:
                linked_offer._check_linked_program()
            except ValidationError:
                continue
            linked_discounts[(linked_offer.program_id.id, linked_offer.product_id.id)] = (
                linked_offer.program_id.reward_ids.filtered("active").discount
            )
        for program in programs:
            if program.limit_usage and program.total_order_count >= program.max_usage:
                continue
            rules = program.rule_ids.filtered(lambda rule: rule.active and rule.mode == "auto")
            rewards = program.reward_ids.filtered("active")
            for rule in rules:
                eligible = candidate_variants.filtered_domain(rule._get_valid_product_domain())
                if not eligible or len(rewards) != 1:
                    continue
                reward = rewards
                if program.ab_sheet_key:
                    for product in (eligible & reward.discount_product_ids).filtered_domain(reward._get_discount_product_domain()).product_tmpl_id:
                        sheet_offers.setdefault(product.id, []).append(
                            program.ab_storefront_offer_id.card_badge_text or program.name
                        )
                    continue
                if reward.reward_type == "product":
                    if (
                        len(rules) != 1 or rule.minimum_amount
                        or rule.reward_point_mode != "unit" or reward.multi_product
                    ):
                        continue
                    eligible &= reward.reward_product_ids
                    buy_qty = ceil(reward.required_points / rule.reward_point_amount)
                    if rule.minimum_qty > buy_qty:
                        continue
                    reward_count = 1 if reward.clear_wallet else floor(
                        buy_qty * rule.reward_point_amount / reward.required_points
                    )
                    offer = {"buy_qty": buy_qty, "free_qty": reward.reward_product_qty * reward_count}
                elif reward.discount_applicability == "specific":
                    eligible = eligible.filtered_domain(reward._get_discount_product_domain())
                    offer = {"program_id": program.id}
                else:
                    continue
                for product in eligible.product_tmpl_id:
                    if product.product_variant_count == 1:
                        if offer.get("free_qty") or product.id not in details:
                            details[product.id] = dict(offer)
                            discount = linked_discounts.get((program.id, product.product_variant_id.id))
                            if discount:
                                details[product.id]["discount_percent"] = discount
        direct_offers = self._ab_direct_sheet_offers()
        for direct_offer in direct_offers:
            for product in direct_offer._qualifying_products().product_tmpl_id & candidates:
                sheet_offers.setdefault(product.id, []).append(direct_offer.card_badge_text or direct_offer.name)
        for offer in (programs.ab_storefront_offer_id | direct_offers).filtered(
            lambda current: current.active and current.offer_type in ("gift", "second_half", "mix_discount", "sheet")
        ):
            if offer.offer_type in ("mix_discount", "sheet"):
                qualifying_products = offer._qualifying_products()
                matching_templates = qualifying_products.product_tmpl_id & candidates
                if not matching_templates:
                    continue
                available = qualifying_products.exists().filtered(lambda item: (
                    item._is_add_to_cart_allowed() and not item._is_sold_out()
                    and offer._remaining_product_offer_units(item) > 0
                )).sorted(lambda item: (item.name, item.id))
                for product in matching_templates:
                    primary = product.product_variant_id
                    if primary not in available:
                        continue
                    collection_products = [
                        {
                            "id": item.id,
                            "name": item.name,
                            "image": self.image_url(item.product_tmpl_id, "image_128")
                            if item.product_tmpl_id.image_128 else
                            "/ab_website_sale_product/static/src/img/placeholders/product_placeholder.jpeg",
                            "url": item.product_tmpl_id._get_product_url(),
                        }
                        for item in available
                        if item.product_tmpl_id != product
                    ]
                    details[product.id] = {
                        "collection_offer": True,
                        "bundle_offer": True,
                        "collection_products": collection_products,
                        "second_item_mode": "group",
                        "offer_type": offer.offer_type,
                        "group_qty": offer.sheet_group_qty if offer.offer_type == "sheet" else offer.buy_qty + offer.gift_qty,
                        "discount_rate": offer.sheet_rate if offer.offer_type == "sheet" else float(offer.second_discount_rate),
                        "buy_qty": 1,
                        "discount_qty": offer.sheet_discount_qty if offer.offer_type == "sheet" else offer.gift_qty,
                        "free_qty": 0,
                        "max_applications": offer.max_applications,
                        "summary": offer._storefront_card_summary(),
                        "description": offer._storefront_card_description(),
                        "badge_text": offer.card_badge_text,
                        "button_text": offer.card_button_text,
                        "offer_id": offer.id,
                        "primary_product_id": primary.id,
                    }
                continue
            product = offer.product_id.product_tmpl_id
            if product in candidates:
                benefit_products = []
                benefit_product_count = 0
                if offer.second_item_mode == "choice":
                    available = self.env["product.product"].browse(
                        offer.second_product_ids.ids
                    ).exists().filtered(lambda item: (
                        item.id != offer.product_id.id
                        and item._is_add_to_cart_allowed()
                        and not item._is_sold_out()
                    ))
                    benefit_product_count = len(available)
                    for item in available.sorted(lambda item: (item.name, item.id))[:4]:
                        benefit_products.append({
                            "id": item.id,
                            "name": item.name,
                            "image": self.image_url(item.product_tmpl_id, "image_128"),
                        })
                details[product.id] = {
                    "second_half": offer.offer_type == "second_half",
                    "bundle_offer": True,
                    "second_item_mode": offer.second_item_mode,
                    "discount_rate": float(offer.second_discount_rate) if offer.offer_type == "second_half" else 100,
                    "buy_qty": offer.buy_qty if offer.offer_type == "gift" else 1,
                    "free_qty": offer.gift_qty if offer.offer_type == "gift" else 0,
                    "max_applications": offer.max_applications,
                    "description": offer._storefront_card_description(),
                    "badge_text": offer.card_badge_text,
                    "button_text": offer.card_button_text,
                    "offer_id": offer.id,
                    "primary_product_id": offer.product_id.id,
                    "benefit_products": benefit_products,
                    "benefit_product_count": benefit_product_count,
                }
        for product_id, labels in sheet_offers.items():
            details.setdefault(product_id, {})["sheet_offers"] = labels
        try:
            pricelist = request.pricelist
        except RuntimeError:
            pricelist = False
        if pricelist:
            today = fields.Date.context_today(self)
            custom_price_offers = self.env["ab_storefront_offer"].sudo().search(
                Domain("website_id", "=", self.id)
                & Domain("company_id", "=", self.company_id.id)
                & (
                    Domain("product_id", "in", candidate_variants.ids)
                    | (
                        Domain("offer_type", "=", "price")
                        & Domain("second_product_ids", "in", candidate_variants.ids)
                    )
                )
                & Domain("offer_type", "in", ("price", "percent", "amount"))
                & Domain("active", "=", True)
                & (
                    (Domain("use_odoo_promotion", "=", True) & Domain("program_id", "in", programs.ids))
                    | (
                        Domain("use_odoo_promotion", "=", False)
                        & Domain("pricelist_id", "=", pricelist.id)
                        & Domain("price_rule_ids", "!=", False)
                        & (Domain("date_from", "=", False) | Domain("date_from", "<=", today))
                        & (Domain("date_to", "=", False) | Domain("date_to", ">=", today))
                    )
                )
                & (
                    Domain("card_badge_text", "!=", False)
                    | Domain("card_button_text", "!=", False)
                    | (Domain("offer_type", "=", "price") & Domain("second_product_ids", "!=", False))
                ),
                order="sequence, id",
            )
            for offer in custom_price_offers:
                eligible = offer._qualifying_products()
                for product in eligible.product_tmpl_id & candidates:
                    if details.get(product.id, {}).get("bundle_offer"):
                        continue
                    card_details = details.setdefault(product.id, {})
                    card_details.update({
                        "badge_text": offer.card_badge_text,
                        "button_text": offer.card_button_text,
                    })
                    if offer.offer_type == "price" and offer.second_product_ids:
                        related = (eligible - product.product_variant_id).filtered(lambda item: (
                            item.active and item.sale_ok and item.product_tmpl_id.website_published
                            and (not item.company_id or item.company_id == self.company_id)
                            and (not item.website_id or item.website_id == self)
                        )).sorted(lambda item: (item.name, item.id))
                        card_details["related_price_products"] = [{
                            "name": item.name,
                            "image": self.image_url(item.product_tmpl_id, "image_128")
                            if item.product_tmpl_id.image_128 else
                            "/ab_website_sale_product/static/src/img/placeholders/product_placeholder.jpeg",
                            "url": item.product_tmpl_id._get_product_url(),
                        } for item in related[:3]]
                        card_details["related_price_count"] = len(related)
        return details

    def _ab_storefront_offer_program_domain(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        domain = [
            ("active", "=", True),
            ("ecommerce_ok", "=", True),
            ("program_type", "in", ["promotion", "buy_x_get_y"]),
            ("trigger", "=", "auto"),
            ("applies_on", "=", "current"),
            *self.env["loyalty.program"]._check_company_domain(
                [self.company_id.id, self.company_id.parent_id.id]
            ),
            "|",
                ("website_id", "=", False),
                ("website_id", "=", self.id),
            "|",
                ("date_from", "=", False),
                ("date_from", "<=", today),
            "|",
                ("date_to", "=", False),
                ("date_to", ">=", today),
        ]
        try:
            pricelist = getattr(request, "pricelist", False)
        except RuntimeError:
            pricelist = False
        if pricelist:
            domain = Domain.AND([
                domain,
                [
                    "|",
                        ("pricelist_ids", "=", False),
                        ("pricelist_ids", "in", [pricelist.id]),
                ],
            ])
        domain = Domain(domain)
        if (pricelist.currency_id if pricelist else self.currency_id) != self.env.ref("base.EGP"):
            domain &= Domain("ab_sheet_key", "=", False) | Domain("ab_sheet_fixed_price", "=", 0)
        excluded = self.env["ab_storefront_offer"]._unavailable_for_customer(self, self.env.user.partner_id)
        programs = excluded.with_context(active_test=False).generated_program_ids | excluded.filtered("use_odoo_promotion").program_id
        return domain & Domain("id", "not in", programs.ids)

    def _ab_storefront_coupon_candidate_domain(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        program_domain = [
            ("active", "=", True),
            ("ecommerce_ok", "=", True),
            ("program_type", "in", ["coupons", "promo_code"]),
            ("trigger", "=", "with_code"),
            ("applies_on", "=", "current"),
            *self.env["loyalty.program"]._check_company_domain(
                [self.company_id.id, self.company_id.parent_id.id]
            ),
            "|", ("website_id", "=", False), ("website_id", "=", self.id),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ]
        try:
            pricelist = getattr(request, "pricelist", False)
        except RuntimeError:
            pricelist = False
        if pricelist:
            program_domain = Domain.AND([
                program_domain,
                ["|", ("pricelist_ids", "=", False), ("pricelist_ids", "in", [pricelist.id])],
            ])
        programs = self.env["loyalty.program"].sudo().search(program_domain)
        domains = []
        for program in programs:
            if program.limit_usage and program.total_order_count >= program.max_usage:
                continue
            for reward in program.reward_ids.filtered(
                lambda item: item.active and item.reward_type == "discount"
                and item.discount_applicability == "specific"
            ):
                if not (
                    reward.discount_product_ids
                    or reward.discount_product_category_id
                    or reward.discount_product_tag_id
                    or (
                        reward.discount_product_domain
                        and reward.discount_product_domain != "[]"
                    )
                ):
                    continue
                domains.append(Domain(
                    "product_variant_ids", "any", reward._get_discount_product_domain()
                ))
        return Domain.OR(domains) if domains else Domain.FALSE

    def _ab_storefront_deal_candidate_domain(self, deals):
        domains = []
        if 'coupon' in deals:
            domains.append(self._ab_storefront_coupon_candidate_domain())
        if 'discount' in deals or 'today' in deals:
            domains.append(self._ab_storefront_offer_candidate_domain())
        return Domain.OR(domains) if domains else Domain.FALSE

    def _ab_storefront_carousel_slides(self):
        self.ensure_one()
        domain = fields.Domain("active", "=", True)
        domain &= fields.Domain("image_1920", "!=", False)
        domain &= fields.Domain("website_id", "=", False) | fields.Domain("website_id", "=", self.id)
        return self.env["ab_website_carousel_slide"].sudo().search(
            domain,
            order="sequence, id",
        )

    def _ab_storefront_carousel_offer_urls(self, slides):
        self.ensure_one()
        eligible_slides = slides.exists().filtered(
            lambda slide: not slide.website_id or slide.website_id == self
        )
        if not eligible_slides:
            return {}
        today = fields.Date.context_today(self)
        offers_sudo = self.env["ab_storefront_offer"].sudo().search([
            ("active", "=", True),
            ("website_id", "=", self.id),
            ("company_id", "=", self.company_id.id),
            ("carousel_slide_id", "in", eligible_slides.ids),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ], order="sequence, id")
        urls = {}
        for offer in offers_sudo:
            product = offer.product_id.product_tmpl_id.with_context(website_id=self.id)
            if not product.active or not product.sale_ok or not product.website_published:
                continue
            urls.setdefault(
                offer.carousel_slide_id.id,
                product._get_product_url(),
            )
        program_domain = Domain([
            ("active", "=", True), ("ecommerce_ok", "=", True),
            ("website_id", "in", [False, self.id]), ("company_id", "in", [False, self.company_id.id]),
            ("ab_program_slide_id", "in", eligible_slides.ids),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ])
        pricelist = getattr(request, "pricelist", False) if request else False
        if pricelist:
            program_domain &= Domain("pricelist_ids", "=", False) | Domain("pricelist_ids", "in", pricelist.ids)
        if (pricelist.currency_id if pricelist else self.currency_id) != self.env.ref("base.EGP"):
            program_domain &= Domain("ab_sheet_fixed_price", "=", 0)
        programs = self.env["loyalty.program"].sudo().search(program_domain, order="sequence, id")
        for program in programs:
            if program.limit_usage and program.total_order_count >= program.max_usage:
                continue
            candidates = program.rule_ids.filtered("active").product_ids
            if program.ab_sheet_key:
                candidates &= program.reward_ids.filtered("active").discount_product_ids
            if candidates or program.ab_sheet_key:
                product = candidates.product_tmpl_id.with_context(website_id=self.id).filtered(
                    lambda p: p.active and p.sale_ok and p.website_published
                    and (not p.website_id or p.website_id == self)
                    and (not p.company_id or p.company_id == self.company_id)
                )[:1]
                if not product:
                    continue
                url = product._get_product_url()
            elif program.program_type in ("coupons", "promo_code", "next_order_coupons"):
                url = "/shop/category?deal=coupon"
            elif program.program_type in ("promotion", "buy_x_get_y"):
                url = "/shop/offers"
            else:
                url = "/shop"
            urls.setdefault(program.ab_program_slide_id.id, url)
        return urls

    def _ab_storefront_customer_testimonials(self):
        self.ensure_one()
        domain = fields.Domain("active", "=", True)
        domain &= fields.Domain("image_1920", "!=", False)
        domain &= fields.Domain("website_id", "=", False) | fields.Domain("website_id", "=", self.id)
        return self.env["ab_ecommerce_customer_testimonial"].sudo().search(
            domain,
            order="sequence, id",
        )
