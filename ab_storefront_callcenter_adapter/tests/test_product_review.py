from uuid import uuid4

from odoo.addons.website_sale.tests.common import MockRequest
from odoo.addons.ab_ecommerce_storefront.controllers.auth import AbStorefrontAuth

from .test_adapter import TestCapture
from ..models.adapter import _CAPTURE
from ..protocol import fingerprint, validate


class TestProductReviewLinks(TestCapture):
    def test_snapshot_contains_website_product_id_not_serial(self):
        self.link_eplus_stock()
        product = self.product.ab_product_id
        product.eplus_serial = product.id + 9000000
        order = self.cart()
        order._cart_add(self.product.id, 1)
        guard = _CAPTURE.set(True)
        try:
            order.write({'ab_callcenter_uuid': str(uuid4()), 'ab_callcenter_endpoint_id': self.endpoint.id})
        finally:
            _CAPTURE.reset(guard)
        snapshot = order._ab_callcenter_snapshot()
        line = snapshot['lines'][0]
        self.assertEqual(line['backend_product_id'], product.id)
        self.assertNotEqual(line['backend_product_id'], product.eplus_serial)
        event = {'version': 1, 'source': self.endpoint.source, 'order_uuid': order.ab_callcenter_uuid,
                 'event_uuid': str(uuid4()), 'revision': 1, 'kind': 'order', 'payload': snapshot}
        event['fingerprint'] = fingerprint(event)
        validate(event)
        for value in (True, 0, -1, '14838', '../14838'):
            line['backend_product_id'] = value
            event['fingerprint'] = fingerprint(event)
            with self.assertRaises(ValueError):
                validate(event)
        order.order_line.is_delivery = True
        self.assertIsNone(order._ab_callcenter_snapshot()['lines'][0]['backend_product_id'])

    def test_login_returns_to_direct_product_page(self):
        target = '/odoo/ecommerce-abdin-products/14838'
        with MockRequest(self.env, website=self.website) as request:
            request.params = {'redirect': target, 'login_success': True}
            request.session.uid = self.env.uid
            request.session['pre_uid'] = None
            controller = AbStorefrontAuth()
            self.assertTrue(controller._is_backend_login_request(target))
            self.assertEqual(controller._login_redirect(self.env.uid, redirect=target), target)
