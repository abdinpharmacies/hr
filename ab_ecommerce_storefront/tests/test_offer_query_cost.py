from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestStorefrontOfferQueryCost(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.company = cls.website.company_id
        cls.egp = cls.env.ref('base.EGP')
        cls.egp.active = True
        cls.pricelist = cls.env['product.pricelist'].create({
            'name': 'Offer query test prices', 'website_id': cls.website.id,
            'company_id': cls.company.id, 'currency_id': cls.egp.id,
        })

    def products(self, count):
        return self.env['product.product'].create([
            {'name': f'Offer query product {index}', 'type': 'service', 'list_price': 100,
             'company_id': self.company.id, 'website_id': self.website.id,
             'is_published': True, 'taxes_id': [Command.clear()]}
            for index in range(count)
        ])

    def program(self, product, **values):
        return self.env['loyalty.program'].create({
            'name': 'Offer query promotion', 'program_type': 'promotion',
            'website_id': self.website.id, 'company_id': self.company.id,
            'trigger': 'auto', 'applies_on': 'current', 'sale_ok': False, 'ecommerce_ok': True,
            'rule_ids': [Command.create({
                'minimum_qty': 1, 'minimum_amount': 0, 'reward_point_amount': 1,
                'reward_point_mode': 'unit', 'product_ids': [Command.set(product.ids)],
            })],
            'reward_ids': [Command.create({
                'reward_type': 'discount', 'discount': 10, 'discount_mode': 'percent',
                'discount_applicability': 'specific', 'required_points': 1,
                'discount_product_ids': [Command.set(product.ids)],
            })], **values,
        })

    def details(self, products):
        self.env.flush_all()
        self.env.invalidate_all()
        website = self.website.with_user(self.website.user_id).with_context(
            lang='en_US', website_id=self.website.id, allowed_company_ids=self.company.ids,
        )
        fake_request = SimpleNamespace(
            env=website.env, website=website, cart=None, pricelist=self.pricelist,
            fiscal_position=self.env['account.fiscal.position'],
        )
        before = self.cr.sql_log_count
        with patch('odoo.addons.ab_ecommerce_storefront.models.website.request', fake_request):
            result = website._ab_storefront_offer_details(products.product_tmpl_id.with_env(website.env))
        return result, self.cr.sql_log_count - before

    def test_unrelated_rules_do_not_add_queries_per_product(self):
        product = self.products(1)
        self.program(product)
        expected, baseline_queries = self.details(product)
        self.assertIn(product.product_tmpl_id.id, expected)
        for other in self.products(40):
            self.program(other)
        actual, expanded_queries = self.details(product)
        self.assertEqual(actual, expected)
        self.assertLessEqual(expanded_queries, baseline_queries + 12)

    def test_program_periods_are_excluded_before_rule_evaluation(self):
        products = self.products(5)
        today = fields.Date.context_today(self.website)
        current = self.program(products[0], date_from=today, date_to=today)
        future = self.program(products[1], date_from=today + timedelta(days=1))
        expired = self.program(products[2], date_to=today - timedelta(days=1))
        open_start = self.program(products[3], date_to=today)
        open_end = self.program(products[4], date_from=today)
        original = type(self.env['loyalty.rule'])._get_valid_product_domain
        evaluated = set()

        def tracked(rule):
            evaluated.add(rule.id)
            return original(rule)

        with patch.object(type(self.env['loyalty.rule']), '_get_valid_product_domain', tracked):
            result, _queries = self.details(products)
        self.assertEqual(set(result), set((products[0] | products[3] | products[4]).product_tmpl_id.ids))
        self.assertTrue(set((current | open_start | open_end).rule_ids.ids) <= evaluated)
        self.assertFalse(set((future | expired).rule_ids.ids) & evaluated)

    def test_price_offer_periods_are_excluded_before_product_evaluation(self):
        products = self.products(3)
        today = fields.Date.context_today(self.website)
        offers = self.env['ab_storefront_offer']
        for product, start, end in (
            (products[0], today, today),
            (products[1], today + timedelta(days=1), False),
            (products[2], False, today - timedelta(days=1)),
        ):
            offers |= offers.create({
                'name': 'Offer query dated price', 'website_id': self.website.id,
                'product_id': product.id, 'offer_type': 'price', 'pricelist_id': self.pricelist.id,
                'price_before': 100, 'price_after': 80, 'card_badge_text': 'Offer',
                'date_from': start, 'date_to': end,
            })
        original = type(offers)._qualifying_products
        evaluated = set()

        def tracked(offer):
            evaluated.update(offer.ids)
            return original(offer)

        with patch.object(type(offers), '_qualifying_products', tracked):
            result, _queries = self.details(products)
        self.assertEqual(set(result), set(products[0].product_tmpl_id.ids))
        self.assertIn(offers[0].id, evaluated)
        self.assertFalse(set(offers[1:].ids) & evaluated)

    def test_product_alternatives_and_custom_domain_keep_eligibility(self):
        products = self.products(3)
        category = self.env['product.category'].create({'name': 'Offer query category'})
        products[1].categ_id = category
        program = self.program(products[0])
        program.rule_ids.write({
            'product_category_id': category.id,
            'product_domain': repr([('list_price', '>=', 100)]),
        })
        program.reward_ids.discount_product_ids = products[:2]
        result, _queries = self.details(products)
        self.assertEqual(set(result), set(products[:2].product_tmpl_id.ids))
        products[1].list_price = 90
        result, _queries = self.details(products)
        self.assertEqual(set(result), set(products[0].product_tmpl_id.ids))

    def test_inactive_rule_products_keep_existing_filtering(self):
        products = self.products(2)
        products[1].active = False
        self.program(products)
        result, _queries = self.details(products)
        self.assertEqual(set(result), set(products[0].product_tmpl_id.ids))

    def test_program_scope_is_applied_before_rule_evaluation(self):
        products = self.products(3)
        current = self.program(products[0])
        other_website = self.env['website'].create({
            'name': 'Offer query other website', 'company_id': self.company.id,
        })
        foreign_website = self.program(products[1], website_id=other_website.id)
        other_pricelist = self.pricelist.copy({'name': 'Offer query other prices'})
        foreign_pricelist = self.program(products[2], pricelist_ids=[Command.set(other_pricelist.ids)])
        original = type(self.env['loyalty.rule'])._get_valid_product_domain
        evaluated = set()

        def tracked(rule):
            evaluated.add(rule.id)
            return original(rule)

        with patch.object(type(self.env['loyalty.rule']), '_get_valid_product_domain', tracked):
            result, _queries = self.details(products)
        self.assertEqual(set(result), set(products[0].product_tmpl_id.ids))
        self.assertTrue(set(current.rule_ids.ids) <= evaluated)
        self.assertFalse(set((foreign_website | foreign_pricelist).rule_ids.ids) & evaluated)

    def test_direct_group_periods_skip_products_and_stock(self):
        products = self.products(2)
        products.write({'type': 'consu'})
        today = fields.Date.context_today(self.website)
        offers = self.env['ab_storefront_offer']
        for start, end in ((today + timedelta(days=1), False), (False, today - timedelta(days=1))):
            with patch.object(type(self.website), '_ab_offer_available_quantities',
                              return_value={product.id: 100 for product in products}):
                offers |= offers.create({
                    'name': 'Offer query dated group', 'offer_type': 'sheet',
                    'website_id': self.website.id, 'product_id': products[0].id,
                    'second_product_ids': [Command.set(products[1:].ids)],
                    'sheet_group_qty': 2, 'sheet_discount_qty': 1, 'sheet_rate': 50,
                    'date_from': start, 'date_to': end,
                })
        with patch.object(type(offers), '_qualifying_products') as qualifying, \
                patch.object(type(products), '_is_sold_out') as stock:
            result, _queries = self.details(products)
        self.assertFalse(result)
        qualifying.assert_not_called()
        stock.assert_not_called()
