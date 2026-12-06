from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, HttpCase, tagged
from odoo.tests.common import TransactionCase, new_test_user

from ..controllers import second_item_offer


@tagged('post_install', '-at_install')
class TestSheetPromotion(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context={**cls.env.context, 'lang': 'en_US'})
        cls.website = cls.env.ref('website.default_website')
        cls.company = cls.website.company_id
        cls.partner = cls.env['res.partner'].create({'name': 'Promotion buyer'})
        cls.products = cls.env['product.product'].create([
            {'name': name, 'list_price': price, 'taxes_id': [Command.clear()]}
            for name, price in [('Sheet A', 300), ('Sheet B', 200), ('Sheet C', 50)]
        ])
        cls.egp = cls.env.ref('base.EGP')
        cls.egp.active = True
        cls.pricelist = cls.env['product.pricelist'].create({
            'name': 'Sheet prices', 'website_id': cls.website.id,
            'company_id': cls.company.id, 'currency_id': cls.egp.id,
        })

    def promotion(self, name, products, group=1, rate=100, **values):
        model = self.env['loyalty.program']
        if 'pos_ok' in model._fields:
            values['pos_ok'] = False
        return model.create({
            'name': name, 'ab_sheet_key': name, 'program_type': 'promotion',
            'website_id': self.website.id, 'company_id': self.company.id,
            'trigger': 'auto', 'applies_on': 'current', 'sale_ok': False, 'ecommerce_ok': True,
            'ab_sheet_group_qty': group, 'rule_ids': [Command.create({
                'minimum_qty': group, 'reward_point_amount': 1,
                'reward_point_mode': 'order', 'product_ids': [Command.set(products.ids)],
                'minimum_amount': 0,
            })],
            'reward_ids': [Command.create({
                'discount': rate, 'discount_mode': 'percent', 'discount_applicability': 'cheapest',
                'discount_product_ids': [Command.set(products.ids)], 'required_points': 1,
            })], **values,
        })

    def test_carousel_on_discount_and_loyalty_form(self):
        image = b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Z4p8AAAAASUVORK5CYII="
        slide = self.env["ab_website_carousel_slide"].create({
            "name": "Offer banner", "website_id": self.website.id, "image_1920": image,
        })
        manager = new_test_user(self.env, login="banner_manager", groups="sales_team.group_sale_manager")
        program = self.promotion("Sheet banner", self.products).with_user(manager)
        program.ab_carousel_slide_id = slide
        self.assertEqual(program.ab_program_slide_id, slide)
        self.assertEqual(program.ab_carousel_image_1920, slide.image_1920)
        home = self.website._ab_storefront_carousel_offer_urls
        self.assertFalse(home(slide))
        product = self.products[1].product_tmpl_id
        product.write({"website_id": self.website.id, "is_published": True})
        self.assertEqual(home(slide), {slide.id: product._get_product_url()})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["ab_storefront_offer"].create({
                "name": "Same banner", "product_id": self.products[0].id, "website_id": self.website.id,
                "offer_type": "gift", "carousel_slide_id": slide.id,
            })
        other_site = self.website.copy({"name": "Other banner website"})
        other_slide = slide.copy({"website_id": other_site.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            program.ab_carousel_slide_id = other_slide
        restricted = new_test_user(self.env, login="banner_sales", groups="sales_team.group_sale_salesman")
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            program.with_user(restricted).write({"ab_carousel_slide_id": False})
        program.ab_carousel_slide_id = False
        self.assertFalse(home(slide))
        offer = self.env["ab_storefront_offer"].create({
            "name": "Gift banner", "product_id": self.products[1].id, "website_id": self.website.id,
            "offer_type": "gift",
        })
        offer.generated_program_ids.with_user(manager).ab_carousel_slide_id = slide
        self.assertEqual(offer.carousel_slide_id, slide)
        self.assertEqual(home(slide), {slide.id: product._get_product_url()})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            program.ab_carousel_slide_id = slide
        offer.active = False
        program.ab_carousel_slide_id = slide
        program.with_env(self.env).active = False
        self.assertFalse(home(slide))

    def cart(self, quantities):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id, 'website_id': self.website.id,
            'company_id': self.company.id, 'pricelist_id': self.pricelist.id,
            'order_line': [Command.create({
                'product_id': product.id, 'price_unit': price, 'product_uom_qty': qty,
            }) for product, qty, price in zip(self.products, quantities, (300, 200, 50)) if qty],
        })

    def apply_promotions(self, order):
        order._update_programs_and_rewards()
        order._auto_apply_rewards()

    def test_manual_sheet_offer_shares_cart_rules_and_employee_list(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company.id)], limit=1)
        self.website.warehouse_id = warehouse
        products = self.products[:2]
        products.write({'is_storable': True})
        for product in products:
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': product.id, 'location_id': warehouse.lot_stock_id.id,
                'inventory_quantity': 5,
            }).action_apply_inventory()
        offer = self.env['ab_storefront_offer'].create({
            'name': 'Two eligible items', 'offer_type': 'sheet', 'website_id': self.website.id,
            'product_id': products[0].id, 'second_product_ids': [Command.set(products[1:].ids)],
            'sheet_group_qty': 2, 'sheet_discount_qty': 2, 'sheet_rate': 30,
        })
        program = offer.generated_program_ids
        cart = self.cart([1, 1, 0])
        self.apply_promotions(cart)
        self.assertEqual(cart.amount_total, 350)
        offer.sheet_fixed_price = 125
        second_cart = self.cart([1, 1, 0])
        self.apply_promotions(second_cart)
        self.assertEqual(second_cart.amount_total, 250)
        self.assertEqual(offer.generated_program_ids, program)
        imported = self.promotion('Imported group', self.products[2:])
        self.env.flush_all()
        staff = new_test_user(self.env, login='group_offer_staff',
                              groups='ab_ecommerce_storefront.group_call_center')
        overview = self.env['ab_storefront_offer_overview'].with_user(staff)
        list_view = self.env.ref('ab_ecommerce_storefront.offer_overview_list')
        new_offer = self.env.ref('ab_ecommerce_storefront.action_new_storefront_offer')
        self.assertIn(f'name="{new_offer.id}"', overview.get_view(list_view.id, 'list')['arch'])
        rows = overview.search([('name', 'in', [offer.name, imported.name])])
        self.assertEqual(len(rows), 2)
        self.assertEqual(set(rows.mapped('source')), {'manual', 'sheet'})
        self.assertEqual(rows.filtered(lambda r: r.source == 'manual').action_open_offer()['res_id'], offer.id)
        with self.assertRaises(AccessError):
            rows.write({'state': 'archived'})
        with self.assertRaises(AccessError):
            overview.with_user(self.env.ref('base.public_user')).search([])
        offer.active = False
        self.assertFalse(program.active)

    def test_cheapest_eligible_applies_once_and_recalculates(self):
        self.promotion('Second half', self.products[:2], group=2, rate=50)
        order = self.cart([2, 2, 1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 950)
        order.order_line.filtered(lambda line: line.product_id == self.products[1]).product_uom_qty = 1
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 750)

    def test_delete_sheet_offer_preserves_confirmed_discount_and_reimport(self):
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company.id)], limit=1)
        self.website.warehouse_id = warehouse
        products = self.products[:2]
        products.write({'is_storable': True})
        for product in products:
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': product.id, 'location_id': warehouse.lot_stock_id.id, 'inventory_quantity': 5,
            }).action_apply_inventory()
        values = {
            'name': 'Deleted spreadsheet offer', 'offer_type': 'sheet', 'website_id': self.website.id,
            'product_id': products[0].id, 'second_product_ids': [Command.set(products[1:].ids)],
            'sheet_key': 'deleted-sheet-history', 'sheet_group_qty': 2,
            'sheet_discount_qty': 1, 'sheet_rate': 50,
        }
        offer = self.env['ab_storefront_offer'].create(values)
        program = offer.generated_program_ids
        order = self.cart([1, 1, 0])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 400)
        order.action_confirm()
        fields = ['name', 'price_unit', 'discount', 'product_uom_qty', 'price_total']
        before = order.order_line.read(fields)
        offer.unlink()
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(offer.exists())
        self.assertEqual(order.order_line.read(fields), before)
        self.assertEqual(order.amount_total, 400)
        self.assertFalse(program.active)
        replacement = self.env['ab_storefront_offer'].create(dict(values, sheet_rate=20))
        self.assertEqual(replacement.generated_program_ids, program)
        self.assertFalse(replacement.generated_program_ids)
        self.assertFalse(order.order_line.reward_id)
        self.assertEqual(order.order_line.read(fields), before)
        self.assertEqual(order.amount_total, 400)

    def test_overlap_choices_and_separate_discount(self):
        monthly = self.promotion('Monthly', self.products, rate=30)
        weekend = self.promotion('Weekend', self.products[:2], group=2, rate=100)
        order = self.cart([1, 1, 1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 350)
        self.assertEqual(order.order_line.reward_id.program_id, weekend)
        monthly.ab_sheet_priority = 1
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 535)
        self.assertEqual(order.order_line.reward_id.program_id, monthly)
        monthly.ab_sheet_priority = 0
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 350)

    def test_unpaired_unit_keeps_its_own_discount(self):
        self.promotion('Monthly', self.products, rate=30)
        self.promotion('Second free', self.products, group=2, rate=100)
        order = self.cart([3])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 600)

    def test_fixed_price_includes_percentage_tax(self):
        country = self.company.account_fiscal_country_id or self.env.ref('base.eg')
        group = self.env['account.tax.group'].create({
            'name': 'Sheet VAT', 'company_id': self.company.id, 'country_id': country.id,
        })
        tax = self.env['account.tax'].create({
            'tax_group_id': group.id, 'country_id': country.id, 'name': 'Sheet VAT', 'amount': 10, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'company_id': self.company.id,
            'price_include_override': 'tax_excluded',
        })
        self.promotion('Taxed final price', self.products[:1], ab_sheet_fixed_price=220)
        order = self.cart([1])
        order.order_line.tax_ids = [Command.set(tax.ids)]
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 220, places=2)

    def test_fixed_price_never_increases_price(self):
        program = self.promotion('Final price', self.products, ab_sheet_fixed_price=190)
        order = self.cart([2, 1, 1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 840)
        self.assertEqual(order.order_line.reward_id.program_id, program)

    def test_native_rule_restrictions(self):
        regular = self.promotion('Regular', self.products, rate=10)
        special = self.promotion('Eligible selection', self.products, rate=50)
        special.rule_ids.product_domain = repr([('id', '=', self.products[1].id)])
        special.rule_ids.minimum_amount = 1000000
        order = self.cart([1, 1])
        self.apply_promotions(order)
        self.assertEqual(order.order_line.reward_id.program_id, regular)
        self.assertEqual(order.amount_total, 480)
        special.rule_ids.minimum_amount = 0
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 400)
        with self.assertRaises(ValidationError):
            special.reward_ids.write({'discount_applicability': 'order'})

    def test_duplicate_keeps_storefront_pricing(self):
        program = self.promotion('Original', self.products, ab_sheet_fixed_price=80)
        duplicate = program.copy()
        self.assertTrue(duplicate.ab_sheet_key)
        self.assertNotEqual(duplicate.ab_sheet_key, program.ab_sheet_key)
        self.assertEqual(duplicate.ab_sheet_fixed_price, 80)
        self.assertFalse(duplicate.sale_ok)
        if 'pos_ok' in program._fields:
            with self.assertRaises(ValidationError):
                program.pos_ok = True
            self.assertFalse(duplicate.pos_ok)

    def test_other_site_and_salesperson(self):
        program = self.promotion('Only this website', self.products)
        user = new_test_user(self.env, login='sheet_salesperson', groups='sales_team.group_sale_salesman')
        with self.assertRaises(AccessError):
            program.with_user(user).write({'ab_sheet_priority': 2})
        order = self.cart([1, 1, 1])
        order.website_id = False
        self.apply_promotions(order)
        self.assertFalse(order.order_line.reward_id.program_id)
        self.assertEqual(order.amount_total, 550)

    def group_offer(self, products=None, **values):
        products = products or self.products[:2]
        with patch.object(type(self.website), '_ab_offer_available_quantities',
                          return_value={product.id: 100 for product in products}):
            return self.env['ab_storefront_offer'].create({
                'name': 'Group offer', 'offer_type': 'sheet', 'website_id': self.website.id,
                'product_id': products[0].id, 'second_product_ids': [Command.set(products[1:].ids)],
                'sheet_group_qty': 2, 'sheet_discount_qty': 1, 'sheet_rate': 50, **values,
            })

    def test_direct_sheet_never_creates_loyalty_and_restores_cart(self):
        before = self.env['loyalty.program'].search_count([])
        offer = self.group_offer(sheet_rate=30)
        order = self.cart([2, 2])
        for _index in range(3):
            self.apply_promotions(order)
            self.assertAlmostEqual(order.amount_total, 940)
        self.assertEqual(order.order_line.ab_storefront_mix_benefit_offer_id, offer)
        self.assertFalse(order.order_line.reward_id)
        self.assertFalse(order.coupon_point_ids)
        self.assertEqual(order._ab_storefront_cart_price_breakdown()['discount'], 60)
        self.assertEqual(order.cart_quantity, 4)
        self.assertFalse(order.copy().order_line.filtered(lambda line: line._ab_is_sheet_benefit()))
        self.assertEqual(self.env['loyalty.program'].search_count([]), before)
        order.order_line.filtered(lambda line: line.product_id == self.products[1]).product_uom_qty = 1
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 740)
        offer.unlink()
        self.assertAlmostEqual(order.amount_total, 800)
        self.assertFalse(order.order_line.ab_storefront_mix_benefit_offer_id)

    def test_direct_sheet_tampered_benefit_cannot_be_confirmed(self):
        self.group_offer(sheet_rate=30)
        order = self.cart([1, 1])
        self.apply_promotions(order)
        benefit = order.order_line.filtered(lambda line: line._ab_is_sheet_benefit())
        self.assertEqual(benefit._prepare_invoice_line()['price_unit'], -60)
        manager = new_test_user(self.env, login='direct_sheet_amount_manager', groups='sales_team.group_sale_manager')
        for values in ({'price_unit': -200}, {'discount': 100}, {'product_uom_qty': 10}):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                benefit.with_user(manager).with_context(ab_storefront_manage_offer_lines=True).write(values)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            (order.order_line - benefit).with_user(manager).write({'product_id': benefit.product_id.id})
        benefit.with_context(ab_storefront_manage_offer_lines=True).price_unit = -200
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_confirm()

    def test_direct_sheet_preserves_baseline_and_rejects_rpc_markers(self):
        offer = self.group_offer(sheet_rate=30)
        order = self.cart([2])
        line = order.order_line
        line.discount = 10
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 459)
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 459)
        manager = new_test_user(self.env, login='direct_sheet_rpc_manager', groups='sales_team.group_sale_manager')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            line.with_user(manager).with_context(ab_storefront_manage_offer_lines=True).write({
                'ab_storefront_mix_benefit_offer_id': offer.id,
            })
        with patch.object(type(self.env['product.pricelist.item']), '_is_discount_feature_enabled', return_value=False):
            line.product_uom_qty = 3
            self.apply_promotions(order)
            self.assertAlmostEqual(order.amount_total, 729)
        offer.active = False
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 810)

    def test_direct_sheet_confirmation_enforces_scope_dates_and_caps(self):
        offer = self.group_offer(sheet_rate=30, max_offer_units=3)
        order = self.cart([1, 1])
        self.apply_promotions(order)
        order.action_confirm()
        self.assertEqual(offer._sold_primary_quantity(), 2)
        second = self.cart([1, 1])
        self.apply_promotions(second)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_confirm()
        offer.active = False
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second._ab_check_offer_eligibility()

    def test_direct_sheet_other_website_cannot_use_offer(self):
        self.group_offer(sheet_rate=30)
        order = self.cart([1, 1])
        other = self.website.copy({'name': 'Other direct offer website'})
        order.website_id = other
        self.apply_promotions(order)
        self.assertAlmostEqual(order.amount_total, 500)
        self.assertFalse(order.order_line.ab_storefront_mix_benefit_offer_id)

    def test_fixed_price_offer_can_be_corrected_to_thirty_percent_on_cheapest_of_two(self):
        offer = self.group_offer(sheet_group_qty=1, sheet_rate=100, sheet_fixed_price=190)
        with patch.object(type(self.website), '_ab_offer_available_quantities',
                          return_value={product.id: 100 for product in self.products[:2]}):
            offer.write({'sheet_group_qty': 2, 'sheet_discount_qty': 1,
                         'sheet_rate': 30, 'sheet_fixed_price': 0})
        self.assertFalse(offer.generated_program_ids)
        for quantities, expected in [([1], 300), ([1, 1], 440), ([2], 510), ([2, 2], 940)]:
            with self.subTest(quantities=quantities):
                order = self.cart(quantities)
                self.apply_promotions(order)
                self.assertAlmostEqual(order.amount_total, expected)

    def test_group_discount_mode_controls_fields_and_server_values(self):
        offer = self.group_offer(sheet_rate=30)
        view = self.env.ref('ab_ecommerce_storefront.storefront_offer_form')
        with patch.object(type(self.website), '_ab_offer_available_quantities',
                          return_value={product.id: 100 for product in self.products[:2]}):
            with Form(offer, view=view) as form:
                self.assertEqual(form.sheet_discount_mode, 'percent')
                with self.assertRaises(AssertionError):
                    form.sheet_fixed_price = 190
                form.sheet_discount_mode = 'fixed'
                with self.assertRaises(AssertionError):
                    form.sheet_rate = 50
                form.sheet_fixed_price = 190
            self.assertEqual(offer.sheet_discount_mode, 'fixed')
            self.assertFalse(offer.generated_program_ids)
            fixed_order = self.cart([1, 1])
            self.apply_promotions(fixed_order)
            self.assertAlmostEqual(fixed_order.amount_total, 490)
            with Form(offer, view=view) as form:
                form.sheet_discount_mode = 'percent'
                self.assertEqual(form.sheet_fixed_price, 0)
                with self.assertRaises(AssertionError):
                    form.sheet_fixed_price = 190
                form.sheet_rate = 30
            self.assertEqual(offer.sheet_discount_mode, 'percent')
            offer.write({'sheet_discount_mode': 'percent', 'sheet_fixed_price': 190, 'sheet_rate': 30})
            self.assertFalse(offer.sheet_fixed_price)
            self.assertFalse(offer.generated_program_ids)
            percent_order = self.cart([1, 1])
            self.apply_promotions(percent_order)
            self.assertAlmostEqual(percent_order.amount_total, 440)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                offer.write({'sheet_discount_mode': 'fixed', 'sheet_fixed_price': 0})

    def test_two_items_required_and_same_product_on_separate_lines(self):
        self.group_offer()
        order = self.cart([1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 300)
        self.assertEqual(len(order.order_line), 1)
        order.write({'order_line': [Command.create({'product_id': self.products[0].id,
                                                   'price_unit': 300, 'product_uom_qty': 1})]})
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 450)
        self.assertEqual(sum(order.order_line.filtered(lambda line: not line.is_reward_line and not line._ab_is_sheet_benefit()).mapped('product_uom_qty')), 2)
        order.order_line.filtered(lambda line: not line.is_reward_line and not line._ab_is_sheet_benefit())[0].product_uom_qty = 3
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 1050)

    def test_disjoint_offers_and_direct_repeat_are_blocked(self):
        first = self.promotion('First group', self.products[:2], group=2, rate=50)
        self.promotion('Unrelated', self.products[2:], rate=100)
        order = self.cart([1, 1, 1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 450)
        self.assertEqual(order.order_line.reward_id.program_id, first)
        coupon = order.coupon_point_ids.filtered(lambda points: points.coupon_id.program_id == first).coupon_id
        self.assertIn('error', order._apply_program_reward(first.reward_ids, coupon))

    def test_fixed_policy_and_price_offer_cannot_stack(self):
        first = self.env['ab_storefront_offer'].create({
            'name': 'Price A', 'website_id': self.website.id, 'product_id': self.products[0].id,
            'offer_type': 'percent', 'percentage_rate': '50', 'pricelist_id': self.pricelist.id,
        })
        self.env['ab_storefront_offer'].create({
            'name': 'Price B', 'website_id': self.website.id, 'product_id': self.products[1].id,
            'offer_type': 'percent', 'percentage_rate': '50', 'pricelist_id': self.pricelist.id,
        })
        self.promotion('Other promotion', self.products[2:], rate=100)
        order = self.cart([2, 1, 1])
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 700)
        self.assertEqual(order.order_line.ab_storefront_price_offer_id, first)
        self.assertFalse(order.order_line.reward_id)
        self.assertFalse(first.once_per_customer)
        self.assertEqual(first.max_applications, 1)
        for values in ({'once_per_customer': True}, {'max_applications': 0}, {'max_applications': 2}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                first.write(values)
        first.active = False
        self.apply_promotions(order)
        self.assertEqual(len(order.order_line.ab_storefront_price_offer_id), 1)
        self.assertEqual(order.amount_total, 750)

    def test_group_cards_skip_stock_checks_for_unrelated_products(self):
        self.products[2:].product_tmpl_id.write({
            'is_published': True, 'website_id': self.website.id,
        })
        website = self.website.with_user(self.website.user_id).with_context(
            website_id=self.website.id, allowed_company_ids=self.company.ids,
        )
        fake_request = SimpleNamespace(
            env=website.env, website=website, cart=None, pricelist=self.pricelist,
            fiscal_position=self.env['account.fiscal.position'],
        )
        for offer_type in ('sheet', 'mix_discount'):
            with self.subTest(offer_type=offer_type):
                offer = self.group_offer(offer_type=offer_type, buy_qty=2, gift_qty=1,
                                         second_discount_rate='50')
                with patch('odoo.addons.ab_ecommerce_storefront.models.website.request', fake_request), \
                        patch.object(type(self.products), '_is_sold_out') as stock_check:
                    details = website._ab_storefront_offer_details(
                        self.products[2:].with_env(website.env).product_tmpl_id,
                    )
                self.assertFalse(details)
                stock_check.assert_not_called()
                offer.active = False

    def test_group_cards_keep_collection_members_outside_the_page(self):
        products = self.products
        fake_request = SimpleNamespace(
            env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
            fiscal_position=self.env['account.fiscal.position'],
        )
        for offer_type in ('sheet', 'mix_discount'):
            with self.subTest(offer_type=offer_type):
                offer = self.group_offer(products, offer_type=offer_type, buy_qty=2,
                                         gift_qty=1, second_discount_rate='50')
                with patch('odoo.addons.ab_ecommerce_storefront.models.website.request', fake_request), \
                        patch.object(type(products), '_is_add_to_cart_allowed', return_value=True), \
                        patch.object(type(products), '_is_sold_out', return_value=False):
                    details = self.website._ab_storefront_offer_details(products[:1].product_tmpl_id)
                self.assertEqual(set(details), set(products[:1].product_tmpl_id.ids))
                card = details[products[0].product_tmpl_id.id]
                self.assertEqual(card['offer_id'], offer.id)
                self.assertEqual({item['id'] for item in card['collection_products']}, set(products[1:].ids))
                offer.active = False

    def test_all_group_cards_show_the_other_products_and_picker(self):
        fourth = self.products[0].copy({'name': 'Sheet D'})
        products = self.products | fourth
        offer = self.group_offer(products)
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
                                       fiscal_position=self.env['account.fiscal.position'])
        with patch.object(type(products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(products), '_is_sold_out', return_value=False), \
                patch.object(type(products.product_tmpl_id), '_get_sales_prices',
                             return_value={p.product_tmpl_id.id: {'price_reduce': p.lst_price} for p in products}), \
                patch('odoo.addons.ab_ecommerce_storefront.models.website.request', fake_request), \
                patch.object(second_item_offer, 'request', fake_request):
            details = self.website._ab_storefront_offer_details(products.product_tmpl_id)
            for product in products:
                card = details[product.product_tmpl_id.id]
                self.assertEqual(card['offer_id'], offer.id)
                self.assertEqual(card['summary'], 'Choose 2 items · 50% off 1')
                self.assertEqual({item['id'] for item in card['collection_products']}, set((products - product).ids))
            with patch.object(type(self.website), '_ab_offer_available_quantities',
                              return_value={product.id: 100 for product in products}):
                offer.sheet_fixed_price = 190
            fixed_details = self.website._ab_storefront_offer_details(products.product_tmpl_id)
            self.assertEqual(fixed_details[products[0].product_tmpl_id.id]['summary'],
                             'Choose 2 items · 1 at EGP 190 each')
            picker = second_item_offer.StorefrontSecondItemOffer().second_items(
                offer.id, primary_product_id=products[2].id, purchase_quantity=1,
            )
            self.assertEqual({item['id'] for item in picker['items']}, set(products.ids))
            self.assertEqual(picker['gift_slots'], 1)

    def test_group_preview_matches_cart_without_creating_orders(self):
        offer = self.group_offer(sheet_rate=30)
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
                                       fiscal_position=self.env['account.fiscal.position'])
        controller = second_item_offer.StorefrontSecondItemOffer()
        self.env.flush_all()
        counts = [self.env[model].search_count([]) for model in ['sale.order', 'sale.order.line', 'loyalty.card']]
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(type(self.products.product_tmpl_id), '_get_sales_prices',
                             return_value={product.product_tmpl_id.id: {'price_reduce': product.lst_price} for product in self.products}), \
                patch.object(second_item_offer, 'request', fake_request):
            first = controller.preview_offer(offer.id, self.products[0].id, 1,
                [{'product_id': self.products[1].id, 'quantity': 1}])
            reverse = controller.preview_offer(offer.id, self.products[1].id, 1,
                [{'product_id': self.products[0].id, 'quantity': 1}])
            repeated = controller.preview_offer(offer.id, self.products[0].id, 1,
                [{'product_id': self.products[0].id, 'quantity': 1}])
            items = controller.second_items(offer.id, primary_product_id=self.products[0].id, purchase_quantity=1)
        self.assertEqual([self.env[model].search_count([]) for model in ['sale.order', 'sale.order.line', 'loyalty.card']], counts)
        self.assertTrue(first['available'])
        self.assertEqual((first['total'], first['saving']), (440, 60))
        self.assertEqual((reverse['total'], reverse['saving']), (440, 60))
        self.assertEqual((repeated['total'], repeated['saving']), (510, 90))
        self.assertTrue(all(item['preview']['available'] for item in items['items']))
        order = self.cart([1, 1])
        self.apply_promotions(order)
        self.assertEqual(first['total'], order.amount_total)

    def test_group_preview_respects_existing_cheaper_item_and_other_offer(self):
        offer = self.group_offer(products=self.products, sheet_rate=30)
        order = self.cart([0, 0, 1])
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=order)
        controller = second_item_offer.StorefrontSecondItemOffer()
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            preview = controller.preview_offer(offer.id, self.products[0].id, 1, [])
            self.assertEqual((preview['total'], preview['saving']), (335, 15))
            self.assertEqual(order.order_line.product_id, self.products[2])
            other = self.promotion('Existing cart offer', self.products[2:], rate=20, ab_sheet_priority=100)
            self.apply_promotions(order)
            self.assertEqual(order.order_line.reward_id.program_id, other)
            blocked = controller.preview_offer(offer.id, self.products[0].id, 1, [])
            self.assertFalse(blocked['available'])

    def test_group_preview_fixed_price_and_foreign_selection(self):
        offer = self.group_offer(sheet_fixed_price=190)
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
                                       fiscal_position=self.env['account.fiscal.position'])
        controller = second_item_offer.StorefrontSecondItemOffer()
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            preview = controller.preview_offer(offer.id, self.products[0].id, 1,
                [{'product_id': self.products[1].id, 'quantity': 1}])
            self.assertEqual((preview['total'], preview['saving']), (490, 10))
            with self.assertRaises(UserError):
                controller.preview_offer(offer.id, self.products[0].id, 1,
                    [{'product_id': self.products[2].id, 'quantity': 1}])
            with self.assertRaises(UserError):
                controller.preview_offer(offer.id, self.products[2].id, 1,
                    [{'product_id': self.products[0].id, 'quantity': 1}])

    def test_group_preview_preserves_website_tax_policy(self):
        tax = self.env['account.tax'].create({
            'name': 'Preview VAT', 'amount': 10, 'amount_type': 'percent', 'type_tax_use': 'sale',
            'country_id': (self.company.account_fiscal_country_id or self.env.ref('base.eg')).id,
            'tax_group_id': self.env['account.tax.group'].create({'name': 'Preview VAT group', 'company_id': self.company.id}).id,
            'company_id': self.company.id, 'price_include_override': 'tax_excluded',
        })
        self.products[:2].taxes_id = [Command.set(tax.ids)]
        offer = self.group_offer(sheet_rate=30)
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
                                       fiscal_position=self.env['account.fiscal.position'])
        controller = second_item_offer.StorefrontSecondItemOffer()
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(type(self.website), '_ab_offer_available_quantities',
                             return_value={product.id: 100 for product in self.products[:2]}), \
                patch.object(second_item_offer, 'request', fake_request):
            for fixed_price in [0, 190]:
                offer.sheet_fixed_price = fixed_price
                preview = controller.preview_offer(offer.id, self.products[0].id, 1,
                    [{'product_id': self.products[1].id, 'quantity': 1}])
                order = self.cart([1, 1])
                self.apply_promotions(order)
                self.assertTrue(preview['available'])
                self.assertAlmostEqual(preview['total'], order.amount_total, places=2)
                self.assertFalse(order.order_line.tax_ids)
                self.assertAlmostEqual(preview['saving'], -sum(order.order_line.filtered(
                    lambda line: line._ab_is_sheet_benefit()).mapped('price_total')), places=2)

    def test_group_preview_uses_existing_quantity_and_rejects_other_website_cart(self):
        offer = self.group_offer(sheet_rate=30)
        order = self.cart([1])
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=order)
        controller = second_item_offer.StorefrontSecondItemOffer()
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            preview = controller.preview_offer(offer.id, self.products[0].id, 1, [])
            self.assertEqual((preview['total'], preview['saving']), (510, 90))
            self.assertEqual(order.order_line.product_uom_qty, 1)
            fake_request.website = self.website.copy({'name': 'Foreign preview website'})
            with self.assertRaises(UserError):
                controller._group_preview(offer, self.products[0].id, 1, [])

    def test_mix_group_preview_matches_native_cart(self):
        offer = self.env['ab_storefront_offer'].create({
            'name': 'Mix preview', 'offer_type': 'mix_discount', 'website_id': self.website.id,
            'product_id': self.products[0].id, 'second_product_ids': [Command.set(self.products[1:2].ids)],
            'buy_qty': 1, 'gift_qty': 1, 'second_discount_rate': '30',
        })
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=None, pricelist=self.pricelist,
                                       fiscal_position=self.env['account.fiscal.position'])
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            preview = second_item_offer.StorefrontSecondItemOffer().preview_offer(offer.id, self.products[0].id, 1,
                [{'product_id': self.products[1].id, 'quantity': 1}])
        order = self.cart([1, 1])
        self.apply_promotions(order)
        self.assertTrue(preview['available'])
        self.assertAlmostEqual(preview['total'], order.amount_total)

    def test_group_preview_matches_pricelist_quantity_break(self):
        offer = self.group_offer(sheet_rate=30)
        self.env['product.pricelist.item'].create({
            'pricelist_id': self.pricelist.id, 'product_id': self.products[0].id,
            'applied_on': '0_product_variant', 'min_quantity': 2, 'compute_price': 'fixed', 'fixed_price': 250,
        })
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'website_id': self.website.id,
            'company_id': self.company.id, 'pricelist_id': self.pricelist.id,
            'order_line': [Command.create({'product_id': self.products[0].id, 'product_uom_qty': 1})],
        })
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=order)
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            preview = second_item_offer.StorefrontSecondItemOffer().preview_offer(offer.id, self.products[0].id, 1, [])
        self.assertEqual(order.order_line.product_uom_qty, 1)
        order.order_line.product_uom_qty = 2
        self.apply_promotions(order)
        self.assertEqual(order.amount_total, 425)
        self.assertEqual(preview['total'], order.amount_total)

    def test_group_dialog_adds_selected_units_and_rejects_foreign_product(self):
        offer = self.group_offer()
        order = self.cart([])
        fake_request = SimpleNamespace(env=self.env, website=self.website, cart=order)
        controller = second_item_offer.StorefrontSecondItemOffer()
        with patch.object(type(self.products), '_is_add_to_cart_allowed', return_value=True), \
                patch.object(type(self.products), '_is_sold_out', return_value=False), \
                patch.object(second_item_offer, 'request', fake_request):
            with self.assertRaises(UserError), self.env.cr.savepoint():
                controller.add_second_item(offer.id, primary_product_id=self.products[0].id,
                                          gift_allocations=[{'product_id': self.products[2].id, 'quantity': 1}])
            self.assertFalse(order.order_line)
            controller.add_second_item(offer.id, primary_product_id=self.products[0].id,
                                      gift_allocations=[{'product_id': self.products[1].id, 'quantity': 1}])
        self.assertEqual(order.amount_total, 400)
        self.assertEqual(order.order_line.reward_id.program_id, offer.generated_program_ids)

    def test_offer_is_reusable_on_another_order(self):
        self.group_offer()
        for _index in range(2):
            order = self.cart([1, 1])
            self.apply_promotions(order)
            order.action_confirm()
            self.assertEqual(order.state, 'sale')
            self.assertEqual(order.amount_total, 400)


@tagged('post_install', '-at_install')
class TestOfferGroupPicker(HttpCase):
    browser_size = '375x812'

    def test_group_cards_and_quantity_picker_on_mobile(self):
        website = self.env.ref('website.default_website')
        arabic = self.env['res.lang'].search([('code', '=', 'ar_001')], limit=1)
        website.language_ids = [Command.link(arabic.id)]
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', website.company_id.id)], limit=1)
        website.warehouse_id = warehouse
        products = self.env['product.product'].create([
            {'name': f'Offer Group QA {index}', 'list_price': price, 'is_storable': True,
             'website_id': website.id, 'is_published': True, 'taxes_id': [Command.clear()]}
            for index, price in enumerate((300, 200, 100, 80))
        ])
        multi_products = self.env['product.product'].create([
            {'name': f'Offer Multi QA {index}', 'list_price': 100, 'is_storable': True,
             'website_id': website.id, 'is_published': True, 'taxes_id': [Command.clear()]}
            for index in range(2)
        ])
        for product in products | multi_products:
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': product.id, 'location_id': warehouse.lot_stock_id.id, 'inventory_quantity': 10,
            }).action_apply_inventory()
        offer = self.env['ab_storefront_offer'].create({
            'name': 'Offer Group QA', 'offer_type': 'sheet', 'website_id': website.id,
            'product_id': products[0].id, 'second_product_ids': [Command.set(products[1:].ids)],
            'sheet_group_qty': 2, 'sheet_discount_qty': 1, 'sheet_rate': 50,
        })
        self.env['ab_storefront_offer'].create({
            'name': 'Offer Multi QA', 'offer_type': 'sheet', 'website_id': website.id,
            'product_id': multi_products[0].id, 'second_product_ids': [Command.set(multi_products[1:].ids)],
            'sheet_group_qty': 3, 'sheet_discount_qty': 1, 'sheet_rate': 50,
        })
        self.browser_js('/shop?search=Offer+Group+QA', """
            (async () => {
                const wait = async (condition) => {
                    for (let attempt = 0; attempt < 150; attempt++) {
                        if (condition()) return;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Offer group UI did not become ready');
                };
                const cards = () => [...document.querySelectorAll('.ab-storefront-product-card')]
                    .filter(card => card.getAttribute('aria-label').startsWith('Offer Group QA'));
                await wait(() => cards().length === 4);
                for (const card of cards()) {
                    if (card.querySelectorAll('.ab-storefront-offer-member').length !== 3) {
                        throw new Error('Every product must show the other three group products');
                    }
                    if (!card.querySelector('.ab-storefront-card-offer-terms').textContent.includes('50')) {
                        throw new Error('The offer terms must be visible on every product card');
                    }
                    const details = card.querySelector('.ab-storefront-offer-details');
                    if (!details || details.open || details.querySelector('p').checkVisibility()) {
                        throw new Error('Long terms must stay collapsed until requested');
                    }
                    details.querySelector('summary').click();
                    if (!details.open || !details.querySelector('p').checkVisibility()) {
                        throw new Error('Offer conditions must remain accessible');
                    }
                    details.querySelector('summary').click();
                    if (card.querySelector('.ab-storefront-card-add').dataset.offerId) {
                        throw new Error('The normal cart button must add only the chosen product');
                    }
                }
                cards()[0].querySelector('.ab-storefront-card-buy-now[data-offer-mode="group"]').click();
                await wait(() => document.querySelectorAll('.ab-storefront-second-picker-item').length === 4);
                const dialog = document.querySelector('.ab-storefront-second-picker');
                const confirm = dialog.querySelector('.ab-storefront-second-picker-confirm');
                if (!confirm.disabled) throw new Error('Choose the required additional item first');
                const tiles = [...dialog.querySelectorAll('.ab-storefront-second-picker-item')];
                if (tiles[0].getBoundingClientRect().top !== tiles[1].getBoundingClientRect().top
                    || tiles[0].getBoundingClientRect().left === tiles[1].getBoundingClientRect().left) {
                    throw new Error('Mobile product tiles must appear side by side');
                }
                if (dialog.querySelector('input[type="range"]')) {
                    throw new Error('Product selection must not require a slider');
                }
                const pick = tiles[0].querySelector('.ab-storefront-second-picker-pick');
                if (tiles.some(tile => tile.querySelector('.ab-storefront-second-picker-controls').checkVisibility())) {
                    throw new Error('A single-item choice must not show quantity steppers');
                }
                pick.click();
                const burst = tiles[0].querySelector('.ab-storefront-second-picker-burst');
                if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches
                    && (!burst || burst.querySelectorAll('svg').length !== 6
                        || burst.getAttribute('aria-hidden') !== 'true'
                        || getComputedStyle(burst).pointerEvents !== 'none')) {
                    throw new Error('Choosing an offer product must restore the decorative gift animation');
                }
                await wait(() => !confirm.disabled);
                if (pick.getAttribute('aria-pressed') !== 'true'
                    || !tiles[0].querySelector('.ab-storefront-second-picker-check').checkVisibility()
                    || getComputedStyle(tiles[0]).boxShadow === 'none') {
                    throw new Error('Selection must have an outline, checkmark and accessible pressed state');
                }
                if (tiles.some(tile => !tile.querySelector('.ab-storefront-second-picker-saving').checkVisibility())
                    || !dialog.querySelector('.ab-storefront-second-picker-prices').checkVisibility()) {
                    throw new Error('Savings must be visible on every choice and in the footer without a scratch reveal');
                }
                const savings = dialog.querySelector('.ab-storefront-second-picker-prices > div:last-child strong');
                if (!tiles[0].querySelector('.ab-storefront-second-picker-saving').textContent.includes(savings.textContent)) {
                    throw new Error('The selected card and footer must show the same server-calculated savings');
                }
                const secondPick = tiles[1].querySelector('.ab-storefront-second-picker-pick');
                const scrollContent = dialog.querySelector('.ab-storefront-second-picker-content');
                scrollContent.scrollTop = scrollContent.scrollHeight;
                const selectedScrollTop = scrollContent.scrollTop;
                const footerHeight = dialog.querySelector('.ab-storefront-second-picker-footer').getBoundingClientRect().height;
                if (!scrollContent.classList.contains('ab-storefront-scroll-region')
                    || !getComputedStyle(scrollContent).getPropertyValue('--ab-scroll-thumb').trim()) {
                    throw new Error('The offer choices must reuse the storefront scrollbar');
                }
                secondPick.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, button: 0 }));
                secondPick.click();
                if (Math.abs(scrollContent.scrollTop - selectedScrollTop) > 1
                    || Math.abs(dialog.querySelector('.ab-storefront-second-picker-footer').getBoundingClientRect().height - footerHeight) > 1
                    || !dialog.querySelector('.ab-storefront-second-picker-prices').checkVisibility()) {
                    throw new Error('Recalculating the offer must keep the footer and product scroll position stable');
                }
                await wait(() => !confirm.disabled);
                if (Math.abs(scrollContent.scrollTop - selectedScrollTop) > 1
                    || tiles.some((tile, index) => dialog.querySelectorAll('.ab-storefront-second-picker-item')[index] !== tile)) {
                    throw new Error('Changing the selection must update the existing cards without a scroll jump');
                }
                if (pick.getAttribute('aria-pressed') !== 'false'
                    || secondPick.getAttribute('aria-pressed') !== 'true'
                    || tiles[0].querySelector('.ab-storefront-second-picker-burst') || confirm.disabled) {
                    throw new Error('Clicking a different product must switch the single selection');
                }
                secondPick.click();
                if (secondPick.getAttribute('aria-pressed') !== 'true' || confirm.disabled) {
                    throw new Error('Clicking the chosen product must retain the single selection');
                }
                await wait(() => !dialog.querySelector('.ab-storefront-second-picker-burst'));
                const originalMatchMedia = window.matchMedia;
                window.matchMedia = query => query === '(prefers-reduced-motion: reduce)'
                    ? { matches: true } : originalMatchMedia.call(window, query);
                try {
                    pick.click();
                    if (pick.getAttribute('aria-pressed') !== 'true'
                        || dialog.querySelector('.ab-storefront-second-picker-burst')) {
                        throw new Error('Reduced motion must preserve selection without decorative animation');
                    }
                } finally {
                    window.matchMedia = originalMatchMedia;
                }
                const search = dialog.querySelector('input[type="search"]');
                search.value = 'no matching offer product';
                search.dispatchEvent(new Event('input', { bubbles: true }));
                await wait(() => !dialog.querySelector('.ab-storefront-second-picker-item'));
                search.value = '';
                search.dispatchEvent(new Event('input', { bubbles: true }));
                await wait(() => dialog.querySelectorAll('.ab-storefront-second-picker-item').length === 4);
                await wait(() => !confirm.disabled);
                if (!dialog.querySelector('[aria-pressed="true"]') || confirm.disabled) {
                    throw new Error('Searching must preserve the offer selection');
                }
                const content = dialog.querySelector('.ab-storefront-second-picker-content');
                const footer = dialog.querySelector('.ab-storefront-second-picker-footer');
                if (content.getBoundingClientRect().bottom > footer.getBoundingClientRect().top + 1) {
                    throw new Error('The footer must not cover the product choices');
                }
                if (document.documentElement.scrollWidth > window.innerWidth) {
                    throw new Error('The offer UI must fit the mobile viewport');
                }
                const translations = await fetch('/web/webclient/translations?mods=ab_ecommerce_storefront&lang=ar_001')
                    .then(response => response.json());
                const messages = translations.modules.ab_ecommerce_storefront.messages;
                if (!messages.some(message => message.id === "Let's add your offer"
                    && message.string === 'يلا نضيف العرض للسلة')) {
                    throw new Error('The offer picker Arabic translation must be loaded by the browser');
                }
                dialog.close();
                await wait(() => !document.querySelector('.ab-storefront-second-picker'));
                const purchase = cards()[0].querySelector('input[name="add_qty"]');
                purchase.value = '2';
                cards()[0].querySelector('.ab-storefront-card-buy-now[data-offer-mode="group"]').click();
                await wait(() => document.querySelector('.ab-storefront-second-picker-confirm:not(:disabled)'));
                const qualified = document.querySelector('.ab-storefront-second-picker');
                if (qualified.querySelector('.ab-storefront-second-picker-summary').textContent.includes('0 / 0')
                    || qualified.querySelector('.ab-storefront-second-picker-pick:not(:disabled)')) {
                    throw new Error('An already qualifying cart must show a ready state without extra selections');
                }
                if (!qualified.querySelector('.ab-storefront-second-picker-footer .ab-storefront-second-picker-summary')
                    || qualified.querySelector('.ab-storefront-second-picker-state:not([hidden])')) {
                    throw new Error('An already qualifying offer must explain disabled choices beside the action without selection hints');
                }
                qualified.close();
                await wait(() => !document.querySelector('.ab-storefront-second-picker'));
                purchase.value = '1';
                const frame = document.createElement('iframe');
                frame.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;z-index:99999;background:white';
                frame.src = '/shop?search=Offer+Group+QA';
                document.body.append(frame);
                const frameCards = () => [...(frame.contentDocument?.querySelectorAll('.ab-storefront-product-card') || [])]
                    .filter(card => card.getAttribute('aria-label').startsWith('Offer Group QA'));
                await wait(() => frameCards().length === 4
                    && frame.contentDocument.body.getAttribute('is-ready') === 'true');
                const card = frameCards()[0];
                const trigger = card.querySelector('.ab-storefront-card-buy-now[data-offer-mode="group"]');
                trigger.click();
                await wait(() => frame.contentDocument.querySelectorAll('.ab-storefront-second-picker-item').length === 4);
                frame.contentDocument.querySelector('.ab-storefront-second-picker').close();
                await wait(() => !frame.contentDocument.querySelector('.ab-storefront-second-picker'));
                const members = [...card.querySelectorAll('.ab-storefront-offer-member')];
                members[0].click();
                await wait(() => members[0].getAttribute('aria-pressed') === 'true');
                members[1].click();
                await wait(() => members[1].getAttribute('aria-pressed') === 'true');
                if (members[0].getAttribute('aria-pressed') !== 'false') {
                    throw new Error('Only the selected group product should be highlighted');
                }
                if (!frame.contentWindow.location.pathname.endsWith('/shop')) {
                    throw new Error('Selecting another product must stay on the catalog');
                }
                const selectedName = members[1].getAttribute('aria-label');
                const primaryName = card.getAttribute('aria-label');
                trigger.click();
                await wait(() => frame.contentWindow.location.pathname.endsWith('/shop/cart')
                    && frame.contentDocument.readyState === 'complete');
                const cartText = frame.contentDocument.body.textContent;
                if (!cartText.includes(primaryName) || !cartText.includes(selectedName)) {
                    throw new Error('The cart must contain the primary and selected group product');
                }
                if (frame.contentDocument.querySelector('.ab-storefront-second-picker[open]')) {
                    throw new Error('A selected product must bypass the picker');
                }
                frame.src = '/ar/shop?search=Offer+Group+QA';
                await wait(() => frameCards().length === 4
                    && frame.contentDocument.documentElement.lang.startsWith('ar')
                    && frame.contentDocument.body.getAttribute('is-ready') === 'true');
                frameCards()[0].querySelector('.ab-storefront-card-buy-now[data-offer-mode="group"]').click();
                await wait(() => frame.contentDocument.querySelectorAll('.ab-storefront-second-picker-item').length === 4);
                const arabicDialog = frame.contentDocument.querySelector('.ab-storefront-second-picker');
                await wait(() => arabicDialog.querySelector('.ab-storefront-second-picker-prices').checkVisibility());
                if (!arabicDialog.textContent.includes('كمّل عرضك')
                    || !arabicDialog.textContent.includes('يلا نضيف العرض للسلة')
                    || !arabicDialog.textContent.includes('توفير العرض')
                    || !arabicDialog.querySelector('.ab-storefront-second-picker-prices').textContent.includes('جنيه')
                    || frame.contentWindow.getComputedStyle(arabicDialog).direction !== 'rtl') {
                    throw new Error('The Arabic picker must use translated text and RTL layout');
                }
                for (const [width, height, columns] of [[375, 812, 2], [812, 375, 3], [1280, 900, 3]]) {
                    frame.style.width = `${width}px`;
                    frame.style.height = `${height}px`;
                    await new Promise(resolve => frame.contentWindow.requestAnimationFrame(resolve));
                    const list = arabicDialog.querySelector('.ab-storefront-second-picker-list');
                    const tracks = frame.contentWindow.getComputedStyle(list).gridTemplateColumns.split(' ');
                    const footer = arabicDialog.querySelector('.ab-storefront-second-picker-footer').getBoundingClientRect();
                    if (tracks.length !== columns || footer.bottom > height
                        || arabicDialog.scrollWidth > arabicDialog.clientWidth) {
                        throw new Error(`The offer picker must fit ${width} by ${height}`);
                    }
                }
                arabicDialog.close();
                frame.src = '/shop?search=Offer+Multi+QA';
                const multiCards = () => [...(frame.contentDocument?.querySelectorAll('.ab-storefront-product-card') || [])]
                    .filter(card => card.getAttribute('aria-label').startsWith('Offer Multi QA'));
                await wait(() => multiCards().length === 2
                    && frame.contentDocument.body.getAttribute('is-ready') === 'true');
                multiCards()[0].querySelector('.ab-storefront-card-buy-now[data-offer-mode="group"]').click();
                await wait(() => frame.contentDocument.querySelectorAll('.ab-storefront-second-picker-item').length === 2);
                const multiDialog = frame.contentDocument.querySelector('.ab-storefront-second-picker');
                const multiTiles = [...multiDialog.querySelectorAll('.ab-storefront-second-picker-item')];
                const multiConfirm = multiDialog.querySelector('.ab-storefront-second-picker-confirm');
                multiTiles[0].querySelector('.ab-storefront-second-picker-pick').click();
                if (!multiConfirm.disabled
                    || !multiTiles[0].querySelector('.ab-storefront-second-picker-controls').checkVisibility()
                    || multiTiles[1].querySelector('.ab-storefront-second-picker-controls').checkVisibility()) {
                    throw new Error('Multi-item offers should reveal quantity controls only for selected products');
                }
                multiTiles[0].querySelector('.ab-storefront-second-picker-step:last-child').click();
                await wait(() => !multiConfirm.disabled);
                if (multiConfirm.disabled
                    || !multiTiles[1].querySelector('.ab-storefront-second-picker-pick').disabled) {
                    throw new Error('Repeated units must fill the required quantity without allowing extra selections');
                }
                multiTiles[0].querySelector('.ab-storefront-second-picker-step:first-child').click();
                multiTiles[1].querySelector('.ab-storefront-second-picker-pick').click();
                await wait(() => !multiConfirm.disabled);
                if (multiConfirm.disabled || multiDialog.querySelectorAll('[aria-pressed="true"]').length !== 2) {
                    throw new Error('Multi-item offers must also support different selected products');
                }
                multiDialog.close();
                console.log('test successful');
            })();
        """, timeout=60)
        self.env.invalidate_all()
        order = self.env['sale.order'].search([('order_line.product_id', 'in', products.ids)])
        self.assertEqual(len(order), 1)
        paid = order.order_line.filtered(lambda line: not line.is_reward_line and not line._ab_is_sheet_benefit())
        self.assertEqual(len(paid), 2)
        self.assertEqual(sum(paid.mapped('product_uom_qty')), 2)
        self.assertEqual(order.order_line.reward_id.program_id, offer.generated_program_ids)
        prices = paid.product_id.mapped('lst_price')
        self.assertAlmostEqual(order.amount_total, sum(prices) - min(prices) / 2)
