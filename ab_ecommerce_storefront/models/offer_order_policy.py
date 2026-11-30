from odoo import _, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _ab_price_offer_candidate(self):
        self.ensure_one()
        empty = self.env["ab_storefront_offer"]
        if not self.website_id or self.company_id != self.website_id.company_id:
            return empty, self.env["sale.order.line"]
        rewards = self.order_line.filtered(
            lambda line: line.is_reward_line and not line.reward_id.program_id.is_payment_program
            and line.product_uom_qty > 0
        )
        if rewards:
            return empty, self.env["sale.order.line"]
        lines = self.order_line.filtered(
            lambda line: not line.display_type and not line.is_reward_line and not line.is_delivery
            and line.product_id and line.product_uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id, round=False,
            ) >= 1
        )
        today = fields.Date.context_today(self)
        offers_sudo = empty.sudo().search([
            ("website_id", "=", self.website_id.id), ("company_id", "=", self.company_id.id),
            ("pricelist_id", "=", self.pricelist_id.id), ("product_id", "in", lines.product_id.ids),
            ("offer_type", "in", ["price", "percent", "amount"]), ("use_odoo_promotion", "=", False),
            "|", ("date_from", "=", False), ("date_from", "<=", today),
            "|", ("date_to", "=", False), ("date_to", ">=", today),
        ])
        offer_sudo = offers_sudo[:1]
        return offer_sudo, lines.filtered(lambda line: line.product_id == offer_sudo.product_id)[:1]

    def _update_programs_and_rewards(self):
        for order in self.filtered(lambda current: current.website_id and current.state == "draft"):
            previous = order.order_line.filtered("ab_storefront_price_offer_id")
            offer_sudo, _line = order._ab_price_offer_candidate()
            affected = previous | order.order_line.filtered(lambda line: line.product_id == offer_sudo.product_id)
            if affected:
                affected._compute_pricelist_item_id()
                for line in affected:
                    line._reset_price_unit()
        return super()._update_programs_and_rewards()

    def _program_check_compute_points(self, programs):
        result = super()._program_check_compute_points(programs)
        if not self.website_id:
            return result
        eligible = programs.filtered(lambda program: (
            not program.is_payment_program and "error" not in result[program]
            and sum(result[program].get("points", [])) >= min(program.reward_ids.mapped("required_points"), default=1)
        ))
        price_offers = self.order_line.ab_storefront_price_offer_id | self.order_line.ab_storefront_mix_benefit_offer_id
        applied = self.order_line.reward_id.program_id & eligible
        selected = eligible.browse() if price_offers else (
            applied[:1] or eligible.sorted(lambda program: (-program.ab_sheet_priority, program.sequence, program.id))[:1]
        )
        for program in programs.filtered(lambda current: not current.is_payment_program) - selected:
            result[program] = {"error": _("Each order can use one offer once. The customer may use an offer again on a new order.")}
        return result

    def _apply_program_reward(self, reward, coupon, **kwargs):
        if self.website_id and not reward.program_id.is_payment_program:
            applied = self.order_line.filtered(
                lambda line: line.is_reward_line and not line.reward_id.program_id.is_payment_program
                and line.product_uom_qty > 0
            )
            if self.order_line.ab_storefront_price_offer_id or self.order_line.ab_storefront_mix_benefit_offer_id or applied:
                return {"error": _("Each order can use one offer once. The customer may use an offer again on a new order.")}
            status = self._program_check_compute_points(reward.program_id)[reward.program_id]
            if "error" in status:
                return status
        return super()._apply_program_reward(reward, coupon, **kwargs)

    def _get_reward_values_product(self, reward, coupon, product=None, **kwargs):
        values = super()._get_reward_values_product(reward, coupon, product=product, **kwargs)
        if self.website_id and not reward.program_id.is_payment_program:
            remaining = reward.reward_product_qty
            for value in values:
                quantity = min(value["product_uom_qty"], remaining)
                value["product_uom_qty"] = quantity
                remaining -= quantity
            values = [value for value in values if value["product_uom_qty"] > 0]
        return values


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _get_applicable_rules_domain(self, products, date, **kwargs):
        domain = fields.Domain(super()._get_applicable_rules_domain(products, date, **kwargs))
        order = kwargs.get("ab_storefront_order")
        if order and order.website_id:
            offer_sudo, selected_line = order._ab_price_offer_candidate()
            line = kwargs.get("ab_storefront_line")
            allowed_ids = offer_sudo.ids if not line or line == selected_line else []
            domain &= (fields.Domain("ab_storefront_offer_id", "=", False)
                       | fields.Domain("ab_storefront_offer_id", "in", allowed_ids))
        return domain


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    def _compute_price(self, product, quantity, uom, date, currency=None, **kwargs):
        price = super()._compute_price(product, quantity, uom, date, currency=currency, **kwargs)
        if self.sudo().ab_storefront_offer_id and kwargs.get("ab_storefront_order"):
            uom = uom or product.uom_id
            units = uom._compute_quantity(quantity, product.uom_id, round=False)
            base_price = product.uom_id._compute_price(product.lst_price, uom)
            currency = currency or self.currency_id
            base_price = product.currency_id._convert(base_price, currency, self.company_id, date, round=False)
            if units >= 1:
                price = base_price - max(0, base_price - price) / units
        return price
