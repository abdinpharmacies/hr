from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _ab_sheet_benefit_total(self, price, taxes):
        account_tax = self.env['account.tax']
        base = account_tax._prepare_base_line_for_taxes_computation(
            None, price_unit=price, quantity=1, tax_ids=taxes,
            currency_id=self.currency_id, partner_id=self.partner_id,
        )
        account_tax._add_tax_details_in_base_line(base, self.company_id)
        account_tax._round_base_lines_tax_details([base], self.company_id)
        return base['tax_details']['total_included_currency']

    def _ab_direct_sheet_plan(self):
        self.ensure_one()
        if (not self.website_id or self.company_id != self.website_id.company_id
                or self.state not in ('draft', 'sent')
                or self.order_line.ab_storefront_price_offer_id
                or self.order_line.filtered(lambda line: line.is_reward_line
                    and not line.reward_id.program_id.is_payment_program and line.product_uom_qty > 0)):
            return {}
        rows = self._ab_sheet_pricing_lines()
        if not rows:
            return {}
        today = fields.Date.context_today(self)
        offers_sudo = self.env['ab_storefront_offer'].sudo().search([
            ('website_id', '=', self.website_id.id), ('company_id', '=', self.company_id.id),
            ('offer_type', '=', 'sheet'), ('active', '=', True),
            '|', ('date_from', '=', False), ('date_from', '<=', today),
            '|', ('date_to', '=', False), ('date_to', '>=', today),
        ])
        offers_sudo -= offers_sudo._unavailable_for_customer(self.website_id, self.partner_id, self)
        proposals = []
        for offer_sudo in offers_sudo:
            if offer_sudo.sheet_fixed_price and self.currency_id != self.env.ref('base.EGP'):
                continue
            products = offer_sudo._qualifying_products()
            eligible = sorted((line for line in rows if line.product_id in products),
                              key=lambda line: (rows[line][1], line._origin.id or 0))
            if sum(rows[line][0] for line in eligible) < offer_sudo.sheet_group_qty:
                continue
            remaining = offer_sudo.sheet_discount_qty
            per_tax = defaultdict(float)
            for line in eligible:
                units, price, gross, taxes, reward_price = rows[line]
                take = min(remaining, units)
                if not take:
                    break
                fraction = (min(1, max(0, price - offer_sudo.sheet_fixed_price) / gross)
                            if offer_sudo.sheet_fixed_price else offer_sudo.sheet_rate / 100)
                if not fraction:
                    continue
                per_tax[taxes] += reward_price * take * fraction
                remaining -= take
            amounts = [(taxes, -self.currency_id.round(amount)) for taxes, amount in per_tax.items()]
            saving = self.currency_id.round(-sum(self._ab_sheet_benefit_total(price, taxes) for taxes, price in amounts))
            if saving > 0:
                proposals.append((offer_sudo.sheet_priority, saving, -offer_sudo.id, offer_sudo.id, amounts))
        if not proposals:
            return {}
        _priority, saving, _rank, offer_id, amounts = max(proposals, key=lambda item: item[:3])
        return {'offer_id': offer_id, 'saving': saving, 'amounts': amounts}

    def _ab_clear_direct_sheet_discount(self):
        self.check_access('write')
        carts = self.filtered(lambda order: order.state in ('draft', 'sent'))
        carts.order_line.filtered(lambda line: line._ab_is_sheet_benefit()).sudo().unlink()

    def _update_programs_and_rewards(self):
        self._ab_clear_direct_sheet_discount()
        result = super()._update_programs_and_rewards()
        values = []
        for order in self.filtered(lambda current: current.state == 'draft'):
            plan = order._ab_direct_sheet_plan()
            if not plan:
                continue
            offer_sudo = self.env['ab_storefront_offer'].sudo().browse(plan['offer_id'])
            product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount')
            values.extend({
                'order_id': order.id, 'product_id': product.id, 'name': offer_sudo.name,
                'product_uom_qty': 1, 'price_unit': price, 'discount': 0,
                'tax_ids': [fields.Command.set(taxes.ids)],
                'ab_storefront_mix_benefit_offer_id': offer_sudo.id, 'sequence': 999,
            } for taxes, price in plan['amounts'])
        if values:
            self.env['sale.order.line'].sudo().with_context(ab_storefront_manage_offer_lines=True).create(values)
        return result

    def _get_no_effect_on_threshold_lines(self):
        return super()._get_no_effect_on_threshold_lines() | self.order_line.filtered(lambda line: line._ab_is_sheet_benefit())

    def _ab_check_offer_eligibility(self, lock=False):
        for order in self.filtered(lambda current: current.state in ('draft', 'sent')):
            marked = order.order_line.filtered(lambda line: line._ab_is_sheet_benefit())
            if not marked:
                continue
            plan = order._ab_direct_sheet_plan()
            expected = sorted((tuple(sorted(taxes.ids)), price) for taxes, price in plan.get('amounts', []))
            actual = sorted((tuple(sorted(line.tax_ids.ids)), line.price_unit) for line in marked)
            product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount')
            if (actual != expected or any(line.product_uom_qty != 1 or line.discount
                or line.product_id != product or line.product_uom_id != product.uom_id
                or line.ab_storefront_mix_benefit_offer_id.id != plan.get('offer_id') for line in marked)):
                raise ValidationError(_('This offer is no longer available for this order.'))
        return super()._ab_check_offer_eligibility(lock=lock)

    def copy_data(self, default=None):
        values_list = super().copy_data(default)
        product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount', raise_if_not_found=False)
        if product:
            for values in values_list:
                if 'order_line' in values:
                    values['order_line'] = [command for command in values['order_line']
                        if command[0] != fields.Command.CREATE or command[2].get('product_id') != product.id]
        return values_list


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _ab_is_sheet_benefit(self):
        self.ensure_one()
        product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount', raise_if_not_found=False)
        return bool(self.ab_storefront_mix_benefit_offer_id or product and self.product_id == product)

    @api.model_create_multi
    def create(self, vals_list):
        product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount', raise_if_not_found=False)
        if any('ab_storefront_mix_benefit_offer_id' in values
               or product and values.get('product_id') == product.id for values in vals_list) and not (
            self.env.su and self.env.context.get('ab_storefront_manage_offer_lines')
        ):
            raise AccessError(_('Applied offers are managed automatically.'))
        return super().create(vals_list)

    def write(self, values):
        product = self.env.ref('ab_ecommerce_storefront.product_sheet_offer_discount', raise_if_not_found=False)
        protected = {'price_unit', 'technical_price_unit', 'discount', 'tax_ids', 'product_uom_qty',
                     'product_id', 'product_uom_id', 'order_id', 'display_type', 'name'}
        managed_change = ('ab_storefront_mix_benefit_offer_id' in values
                          or product and values.get('product_id') == product.id
                          or protected.intersection(values) and any(line._ab_is_sheet_benefit() for line in self))
        if managed_change and not (
            self.env.su and self.env.context.get('ab_storefront_manage_offer_lines')
        ):
            raise AccessError(_('Applied offers are managed automatically.'))
        return super().write(values)

    def _show_in_cart(self):
        return not self._ab_is_sheet_benefit() and super()._show_in_cart()

    def _is_reorder_allowed(self):
        return not self._ab_is_sheet_benefit() and super()._is_reorder_allowed()

    def _is_sellable(self):
        return not self._ab_is_sheet_benefit() and super()._is_sellable()

    def _can_be_invoiced_alone(self):
        return not self._ab_is_sheet_benefit() and super()._can_be_invoiced_alone()

    def _is_discount_line(self):
        return self._ab_is_sheet_benefit() or super()._is_discount_line()

    def _get_display_price(self):
        if self._ab_is_sheet_benefit():
            return self.price_unit
        return super()._get_display_price()

    def _compute_discount(self):
        benefits = self.filtered(lambda line: line._ab_is_sheet_benefit())
        return super(SaleOrderLine, self - benefits)._compute_discount()

    def _compute_price_unit(self):
        benefits = self.filtered(lambda line: line._ab_is_sheet_benefit())
        return super(SaleOrderLine, self - benefits)._compute_price_unit()

    def _reset_price_unit(self):
        if self._ab_is_sheet_benefit():
            return
        return super()._reset_price_unit()

    def _compute_name(self):
        benefits = self.filtered(lambda line: line._ab_is_sheet_benefit())
        return super(SaleOrderLine, self - benefits)._compute_name()

    def _compute_tax_ids(self):
        benefits = self.filtered(lambda line: line._ab_is_sheet_benefit())
        return super(SaleOrderLine, self - benefits)._compute_tax_ids()

    def _can_be_edited_on_portal(self):
        return not self._ab_is_sheet_benefit() and super()._can_be_edited_on_portal()
