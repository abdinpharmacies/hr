from math import floor

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import format_amount, formatLang


class StorefrontSecondItemOffer(http.Controller):
    def _gift_purchase_quantity(self, offer, requested):
        if requested is None:
            return offer.buy_qty
        if type(requested) is not int or requested < 1 or requested > 1000:
            raise UserError(request.env._("Choose a valid purchase quantity."))
        return max(offer.buy_qty, requested)

    def _get_offer(self, offer_id):
        website = request.website
        today = fields.Date.context_today(website)
        offer = request.env["ab_storefront_offer"].sudo().search([
            ("id", "=", int(offer_id)),
            ("website_id", "=", website.id),
            ("company_id", "=", website.company_id.id),
            ("offer_type", "in", ["second_half", "gift", "mix_discount", "sheet"]),
            ("use_odoo_promotion", "=", False),
            ("active", "=", True),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ], limit=1)
        if not offer or (offer.offer_type != "sheet" and not offer.generated_program_ids.filtered("active")):
            raise UserError(request.env._("This offer is no longer available."))
        if offer in request.env["ab_storefront_offer"]._unavailable_for_customer(
            website, request.env.user.partner_id, request.cart,
        ):
            raise UserError(request.env._("This offer is no longer available for this customer."))
        return offer

    @http.route("/shop/offer/second-items", type="jsonrpc", auth="public", methods=["POST"], website=True, readonly=True)
    def second_items(self, offer_id, search="", offset=0, purchase_quantity=None, primary_product_id=None):
        offer = self._get_offer(offer_id)
        group_offer = offer.offer_type in ("sheet", "mix_discount")
        if group_offer and (type(primary_product_id) is not int or primary_product_id not in offer._qualifying_products().ids):
            raise UserError(request.env._("Choose an eligible offer product."))
        if not group_offer and offer.second_item_mode != "choice":
            raise UserError(request.env._("This offer uses the same benefit product."))
        product_ids = offer._qualifying_products().ids if group_offer else (offer.second_product_ids - offer.product_id).ids
        candidates = request.env["product.product"].sudo().browse(product_ids).exists().filtered_domain([
            ("sale_ok", "=", True), ("company_id", "in", [False, request.website.company_id.id]),
            ("website_id", "in", [False, request.website.id]),
        ])
        term = str(search or "").strip()[:80]
        if term:
            candidates = candidates.filtered_domain([("name", "ilike", term)])
        candidates = candidates.sorted(lambda product: (product.name, product.id))
        available = candidates.filtered(lambda product: (
            product._is_add_to_cart_allowed() and not product._is_sold_out()
            and (not group_offer or offer._remaining_product_offer_units(product) > 0)
        ))
        start = max(0, min(int(offset), 1000))
        page = available[start:start + 12]
        prices = page.product_tmpl_id._get_sales_prices(request.website)
        gift_slots = 0
        allocations = {}
        if group_offer:
            quantity = self._group_purchase_quantity(purchase_quantity)
            cart = request.cart
            if cart and (cart.website_id != request.website or cart.company_id != request.website.company_id):
                raise UserError(request.env._("This cart is not available for this website."))
            total = self._group_cart_quantity(cart, offer) if cart else 0
            group_qty = offer.sheet_group_qty if offer.offer_type == "sheet" else offer.buy_qty + offer.gift_qty
            gift_slots = max(0, group_qty - floor(total) - quantity)
        if offer.offer_type == "gift":
            purchase_quantity = self._gift_purchase_quantity(offer, purchase_quantity)
            cart = request.cart
            if cart and (cart.website_id != request.website or cart.company_id != request.website.company_id):
                raise UserError(request.env._("This cart is not available for this website."))
            paid_quantity = sum(
                line.product_uom_id._compute_quantity(line.product_uom_qty, offer.product_id.uom_id, round=False)
                for line in cart.order_line.filtered(
                    lambda line: not line.is_reward_line and line.product_id == offer.product_id
                )
            ) if cart else 0
            applications = floor((paid_quantity + purchase_quantity) / offer.buy_qty)
            if offer.max_applications:
                applications = min(applications, offer.max_applications)
            gift_slots = applications * offer.gift_qty
            if cart:
                allocations = {
                    line.product_id.id: int(line.product_uom_qty)
                    for line in cart.order_line.filtered(
                        lambda line: line.is_reward_line
                        and line.reward_id.program_id in offer.generated_program_ids
                    )
                }
        previews = {}
        preview = None
        offer_rule = None
        if group_offer:
            offer_rule = self._group_offer_rule(offer)
            if gift_slots == 1:
                previews = {product.id: self._group_preview(
                    offer, primary_product_id, purchase_quantity,
                    [{"product_id": product.id, "quantity": 1}],
                ) for product in page}
            elif not gift_slots:
                preview = self._group_preview(offer, primary_product_id, purchase_quantity, [])
        return {
            "items": [{
                "id": product.id,
                "name": product.name,
                "image": request.website.image_url(product.product_tmpl_id, "image_256")
                if product.product_tmpl_id.image_256 else
                "/ab_website_sale_product/static/src/img/placeholders/product_placeholder.jpeg",
                "price": format_amount(
                    request.env, prices[product.product_tmpl_id.id]["price_reduce"],
                    request.website.currency_id,
                ),
                "preview": previews.get(product.id),
                "discounted_price": format_amount(
                    request.env, prices[product.product_tmpl_id.id]["price_reduce"] * (
                        1 - float(offer.second_discount_rate) / 100
                    ) if offer.offer_type == "second_half" else 0,
                    request.website.currency_id,
                ),
            } for product in page],
            "has_more": len(available) > start + len(page),
            "offer_type": offer.offer_type,
            "gift_slots": gift_slots,
            "allocations": allocations,
            "offer_rule": offer_rule,
            "preview": preview,
        }

    @http.route("/shop/offer/preview", type="jsonrpc", auth="public", methods=["POST"], website=True, readonly=True)
    def preview_offer(self, offer_id, primary_product_id, purchase_quantity=None, gift_allocations=None):
        offer = self._get_offer(offer_id)
        if offer.offer_type not in ("sheet", "mix_discount"):
            raise UserError(request.env._("Choose an eligible offer product."))
        return self._group_preview(offer, primary_product_id, purchase_quantity, gift_allocations)

    @http.route("/shop/offer/add-second-item", type="jsonrpc", auth="public", methods=["POST"], website=True)
    def add_second_item(
        self, offer_id, second_product_id=None, gift_allocations=None,
        purchase_quantity=None, primary_product_id=None,
    ):
        offer = self._get_offer(offer_id)
        if offer.offer_type in ("mix_discount", "sheet"):
            return self._add_group_offer(offer, primary_product_id, purchase_quantity, gift_allocations)
        if offer.offer_type == "gift":
            purchase_quantity = self._gift_purchase_quantity(offer, purchase_quantity)
        first = request.env["product.product"].sudo().browse(offer.product_id.id).exists()
        allocation_ids = []
        if offer.offer_type == "gift" and gift_allocations is not None:
            if offer.second_item_mode != "choice":
                raise UserError(request.env._("This offer uses the same benefit product."))
            if not isinstance(gift_allocations, list) or not gift_allocations or len(gift_allocations) > 100:
                raise UserError(request.env._("Choose the required number of gifts."))
            allocation_ids = [item.get("product_id") for item in gift_allocations if isinstance(item, dict)]
            if len(allocation_ids) != len(gift_allocations) or any(type(item) is not int for item in allocation_ids):
                raise UserError(request.env._("Choose eligible gift products and valid quantities."))
            if len(set(allocation_ids)) != len(allocation_ids):
                raise UserError(request.env._("Choose eligible gift products and valid quantities."))
            if any(product_id not in offer.second_product_ids.ids for product_id in allocation_ids):
                raise UserError(request.env._("Choose eligible gift products and valid quantities."))
            second_product_id = allocation_ids[0]
        second_id = first.id if offer.second_item_mode == "same" else int(second_product_id or 0)
        if offer.second_item_mode == "choice" and second_id not in offer.second_product_ids.ids:
            raise UserError(request.env._("Choose an eligible benefit product."))
        second = request.env["product.product"].sudo().browse(second_id).exists()
        if not first or not second:
            raise UserError(request.env._("An item in this offer is no longer available."))
        chosen = request.env["product.product"].sudo().browse(allocation_ids).exists() if allocation_ids else second
        if allocation_ids and len(chosen) != len(allocation_ids):
            raise UserError(request.env._("Choose eligible gift products and valid quantities."))
        for product in first | chosen:
            if not product or not product._is_add_to_cart_allowed() or product._is_sold_out():
                raise UserError(request.env._("An item in this offer is no longer available."))
        order = request.cart or request.website._create_cart()
        if order.website_id != request.website or order.company_id != request.website.company_id:
            raise UserError(request.env._("This cart is not available for this website."))
        with request.env.cr.savepoint():
            if offer.offer_type == "gift":
                result = order.with_context(skip_cart_verification=True)._cart_add(first.id, quantity=purchase_quantity)
                if result["added_qty"] != purchase_quantity:
                    raise UserError(request.env._("The required purchase quantity is no longer available."))
                order._update_programs_and_rewards()
                program = offer.generated_program_ids.filtered("active")
                reward = program.reward_ids.filtered("active")
                coupon = order.coupon_point_ids.coupon_id.filtered(lambda candidate: candidate.program_id == program)
                if len(reward) != 1 or len(coupon) != 1:
                    raise UserError(request.env._("The gift could not be applied. Please try again."))
                lines = order.order_line.filtered(lambda line: line.reward_id == reward)
                lines._reset_loyalty()
                allocations = None
                if gift_allocations is not None:
                    allocations = {
                        item["product_id"]: item.get("quantity") for item in gift_allocations
                    }
                values = order._get_reward_line_values(
                    reward, coupon, product=second, gift_allocations=allocations,
                )
                order._write_vals_from_reward_vals(values, lines)
            elif offer.second_item_mode == "same":
                result = order.with_context(skip_cart_verification=True)._cart_add(first.id, quantity=2)
                if result["added_qty"] != 2:
                    raise UserError(request.env._("Two units are required for this offer."))
            else:
                for product in (first, second):
                    result = order.with_context(skip_cart_verification=True)._cart_add(product.id, quantity=1)
                    if result["added_qty"] != 1:
                        raise UserError(request.env._("An item in this offer is no longer available."))
            order._verify_cart_after_update()
            if not order.order_line.filtered(
                lambda line: line.is_reward_line and line.reward_id.program_id in offer.generated_program_ids
            ):
                raise UserError(request.env._("The offer could not be applied. Please try again."))
        return {"url": "/shop/cart"}

    def _group_purchase_quantity(self, quantity):
        if quantity is None:
            return 1
        if type(quantity) is not int or not 1 <= quantity <= 1000:
            raise UserError(request.env._("Choose a valid purchase quantity."))
        return quantity

    def _group_cart_quantity(self, cart, offer):
        return sum(
            line.product_uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id, round=False)
            for line in cart.order_line.filtered(lambda current: (
                not current.is_reward_line and current.product_id in offer._qualifying_products()
                and current.product_uom_qty > 0
            ))
        )

    def _group_offer_rule(self, offer):
        quantity = offer.sheet_group_qty if offer.offer_type == "sheet" else offer.buy_qty + offer.gift_qty
        if offer.offer_type == "sheet" and offer.sheet_fixed_price:
            if quantity == 2:
                return request.env._("Buy two items · the cheapest for %(price)s",
                                     price=self._preview_amount(offer.sheet_fixed_price, request.website.currency_id))
            return request.env._("Buy %(quantity)s items · the cheapest for %(price)s",
                                 quantity=quantity, price=self._preview_amount(offer.sheet_fixed_price, request.website.currency_id))
        rate = offer.sheet_rate if offer.offer_type == "sheet" else float(offer.second_discount_rate)
        if quantity == 2:
            return request.env._("Buy two items · %(rate)s%% off the cheapest", rate=f"{rate:g}")
        return request.env._("Buy %(quantity)s items · %(rate)s%% off the cheapest",
                             quantity=quantity, rate=f"{rate:g}")

    def _preview_amount(self, amount, currency):
        if currency == request.env.ref("base.EGP"):
            return request.env._("%(amount)s EGP", amount=formatLang(request.env, amount, digits=currency.decimal_places))
        return format_amount(request.env, amount, currency)

    def _group_preview(self, offer, primary_product_id, purchase_quantity, allocations):
        products = offer._qualifying_products()
        if type(primary_product_id) is not int or primary_product_id not in products.ids:
            raise UserError(request.env._("Choose an eligible offer product."))
        quantity = self._group_purchase_quantity(purchase_quantity)
        if not isinstance(allocations, list) or len(allocations) > 100:
            raise UserError(request.env._("Choose eligible offer products and valid quantities."))
        selected = {primary_product_id: quantity}
        seen = set()
        for item in allocations:
            if not isinstance(item, dict):
                raise UserError(request.env._("Choose eligible offer products and valid quantities."))
            product_id, count = item.get("product_id"), item.get("quantity")
            if (type(product_id) is not int or product_id in seen or product_id not in products.ids
                    or type(count) is not int or not 1 <= count <= 1000):
                raise UserError(request.env._("Choose eligible offer products and valid quantities."))
            seen.add(product_id)
            selected[product_id] = selected.get(product_id, 0) + count
        cart = request.cart
        if cart and (cart.website_id != request.website or cart.company_id != request.website.company_id
                     or cart.state != "draft"):
            raise UserError(request.env._("This cart is not available for this website."))
        group_qty = offer.sheet_group_qty if offer.offer_type == "sheet" else offer.buy_qty + offer.gift_qty
        required = max(0, group_qty - floor(self._group_cart_quantity(cart, offer) if cart else 0) - quantity)
        if sum(item["quantity"] for item in allocations) != required:
            raise UserError(request.env._("Choose exactly %(count)s additional eligible items.", count=required))
        products_sudo = request.env["product.product"].sudo().browse(list(selected)).exists()
        if len(products_sudo) != len(selected) or any(
            (product.company_id and product.company_id != request.website.company_id)
            or (product.website_id and product.website_id != request.website)
            or not product._is_add_to_cart_allowed() or product._is_sold_out()
            for product in products_sudo
        ):
            raise UserError(request.env._("An item in this offer is no longer available."))
        preview_sudo = self._group_preview_order(cart, products_sudo, selected)
        unavailable = {"available": False, "reason": request.env._("This selection cannot use this offer.")}
        currency = preview_sudo.currency_id
        if offer.offer_type == "sheet":
            plan = preview_sudo._ab_direct_sheet_plan()
            if plan.get("offer_id") != offer.id:
                return unavailable
            saving = plan["saving"]
        else:
            points = preview_sudo._get_applicable_program_points()
            program_sudo = offer.generated_program_ids.filtered(
                lambda program: program.active and points.get(program, 0) >= min(program.reward_ids.mapped("required_points"), default=1)
            )[:1]
            unavailable = {"available": False, "reason": request.env._("This selection cannot use this offer.")}
            if not program_sudo:
                return unavailable
            reward_sudo = program_sudo.reward_ids.filtered("active")
            if len(reward_sudo) != 1 or reward_sudo.reward_type != "discount":
                return unavailable
            coupon_sudo = request.env["loyalty.card"].sudo().new({"program_id": program_sudo.id})
            reward_values = preview_sudo._get_reward_values_discount(reward_sudo, coupon_sudo)
            reward_lines_sudo = preview_sudo.env["sale.order.line"].concat(*[
                preview_sudo.env["sale.order.line"].new(dict(values, order_id=preview_sudo.id))
                for values in reward_values
            ])
            currency = preview_sudo.currency_id
            saving = currency.round(-sum(reward_lines_sudo.mapped("price_total")))
        eligible_lines_sudo = preview_sudo.order_line.filtered(lambda line: (
            not line.is_reward_line and line.product_id in products
        ))
        subtotal = currency.round(sum(eligible_lines_sudo.mapped("price_total")))
        total = currency.round(max(0, subtotal - saving))
        if saving <= 0:
            return unavailable
        return {"available": True, "subtotal": subtotal, "total": total, "saving": saving,
                "total_display": self._preview_amount(total, currency),
                "saving_display": self._preview_amount(saving, currency)}

    def _group_preview_order(self, cart, products_sudo, selected):
        website = request.website
        partner = cart.partner_id if cart else request.env.user.partner_id
        preview_sudo = request.env["sale.order"].sudo().with_company(website.company_id).new({
            "company_id": website.company_id.id, "website_id": website.id, "partner_id": partner.id,
            "partner_invoice_id": (cart.partner_invoice_id if cart else partner).id,
            "partner_shipping_id": (cart.partner_shipping_id if cart else partner).id,
            "pricelist_id": (cart.pricelist_id if cart else request.pricelist).id,
            "fiscal_position_id": (cart.fiscal_position_id if cart else request.fiscal_position).id,
            "state": "draft", "date_order": cart.date_order if cart else fields.Datetime.now(),
            "disabled_auto_rewards": [fields.Command.set(cart.disabled_auto_rewards.ids if cart else [])],
            "code_enabled_rule_ids": [fields.Command.set(cart.code_enabled_rule_ids.ids if cart else [])],
        }, origin=cart or None)
        lines_sudo = preview_sudo.env["sale.order.line"]
        origins = {}
        if cart:
            for line in cart.order_line.filtered(lambda current: not current._ab_is_sheet_benefit()):
                values = {name: line[name] for name in (
                    "product_id", "product_uom_id", "product_uom_qty", "price_unit", "technical_price_unit",
                    "discount", "tax_ids", "display_type", "is_delivery", "is_downpayment", "sequence",
                    "reward_id", "reward_identifier_code", "coupon_id", "combo_item_id",
                )}
                copy_sudo = lines_sudo.new(dict(values, order_id=preview_sudo.id), origin=line)
                lines_sudo |= copy_sudo
                origins[line.id] = copy_sudo
        preview_sudo.order_line = lines_sudo
        for product in products_sudo:
            matching = cart._cart_find_product_line(product.id, uom_id=product.uom_id.id)[:1] if cart else False
            if matching and matching.id in origins:
                origins[matching.id].product_uom_qty += selected[product.id]
            else:
                lines_sudo |= preview_sudo.env["sale.order.line"].new({
                    "order_id": preview_sudo.id, "product_id": product.id,
                    "product_uom_id": product.uom_id.id, "product_uom_qty": selected[product.id],
                })
                preview_sudo.order_line = lines_sudo
        return preview_sudo

    def _add_group_offer(self, offer, primary_product_id, purchase_quantity, allocations):
        if type(primary_product_id) is not int or primary_product_id not in offer._qualifying_products().ids:
            raise UserError(request.env._("Choose an eligible offer product."))
        quantity = self._group_purchase_quantity(purchase_quantity)
        if not isinstance(allocations, list) or len(allocations) > 100:
            raise UserError(request.env._("Choose eligible offer products and valid quantities."))
        selected = {primary_product_id: quantity}
        seen = set()
        for item in allocations:
            if not isinstance(item, dict):
                raise UserError(request.env._("Choose eligible offer products and valid quantities."))
            product_id, count = item.get("product_id"), item.get("quantity")
            if (type(product_id) is not int or product_id in seen or product_id not in offer._qualifying_products().ids
                    or type(count) is not int or not 1 <= count <= 1000):
                raise UserError(request.env._("Choose eligible offer products and valid quantities."))
            seen.add(product_id)
            selected[product_id] = selected.get(product_id, 0) + count
        order = request.cart or request.website._create_cart()
        if (order.website_id != request.website or order.company_id != request.website.company_id
                or order.state != "draft"):
            raise UserError(request.env._("This cart is not available for this website."))
        group_qty = offer.sheet_group_qty if offer.offer_type == "sheet" else offer.buy_qty + offer.gift_qty
        required = max(0, group_qty - floor(self._group_cart_quantity(order, offer)) - quantity)
        if sum(item["quantity"] for item in allocations) != required:
            raise UserError(request.env._("Choose exactly %(count)s additional eligible items.", count=required))
        products_sudo = request.env["product.product"].sudo().browse(list(selected)).exists()
        if len(products_sudo) != len(selected) or any(
            (product.company_id and product.company_id != order.company_id)
            or (product.website_id and product.website_id != order.website_id)
            or not product._is_add_to_cart_allowed() or product._is_sold_out()
            for product in products_sudo
        ):
            raise UserError(request.env._("An item in this offer is no longer available."))
        with request.env.cr.savepoint():
            for product_id, count in selected.items():
                result = order.with_context(skip_cart_verification=True)._cart_add(product_id, quantity=count)
                if result["added_qty"] != count:
                    raise UserError(request.env._("An item in this offer is no longer available."))
            order._verify_cart_after_update()
            order._ab_check_offer_eligibility()
            if not order.order_line.filtered(lambda line: (
                line.ab_storefront_mix_benefit_offer_id == offer
                or line.is_reward_line and line.reward_id.program_id in offer.generated_program_ids
            )):
                raise UserError(request.env._("The offer could not be applied. Please try again."))
        return {"url": "/shop/cart"}
