from unittest.mock import patch
from uuid import uuid4

from odoo.exceptions import AccessError
from odoo.http import Response
from odoo.addons.website_sale.tests.common import MockRequest
from werkzeug.exceptions import Forbidden, NotFound

from .test_adapter import TestCapture
from ..controllers.portal import BackendOrder
from ..models.adapter import _CAPTURE


class TestProductReviewLinks(TestCapture):
    def _product_order(self):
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
        return order, product

    def test_product_review_resolves_remote_id_and_rejects_unrelated_products(self):
        order, product = self._product_order()
        controller = BackendOrder()
        with MockRequest(self.env, website=self.website) as request:
            request.redirect = lambda url: Response(status=303, headers={'Location': url})
            response = controller.open_backend_product(self.endpoint.source, order.ab_callcenter_uuid, str(product.eplus_serial))
            self.assertEqual(response.headers['Location'], '/odoo/ecommerce-abdin-products/' + str(product.id))
            self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
            for serial in ('999999999', '', '../1', '0', '-1'):
                with self.assertRaises(NotFound):
                    controller.open_backend_product(self.endpoint.source, order.ab_callcenter_uuid, serial)
            with self.assertRaises(NotFound):
                controller.open_backend_product(str(uuid4()), order.ab_callcenter_uuid, str(product.eplus_serial))
            response = controller.open_backend_order(self.endpoint.source, order.ab_callcenter_uuid)
            self.assertEqual(response.headers['Location'], '/odoo/ecommerce-orders/' + str(order.id))

    def test_product_review_requires_internal_order_and_product_access(self):
        order, product = self._product_order()
        controller = BackendOrder()
        with MockRequest(self.env(user=self.website.user_id.id, su=False), website=self.website):
            with self.assertRaises(Forbidden):
                controller.open_backend_product(self.endpoint.source, order.ab_callcenter_uuid, str(product.eplus_serial))
        with MockRequest(self.env, website=self.website):
            with patch.object(type(self.env['sale.order']), 'search', side_effect=AccessError('denied')):
                with self.assertRaises(NotFound):
                    controller.open_backend_product(self.endpoint.source, order.ab_callcenter_uuid, str(product.eplus_serial))
            with patch.object(type(product), 'check_access', side_effect=AccessError('denied')):
                with self.assertRaises(NotFound):
                    controller.open_backend_product(self.endpoint.source, order.ab_callcenter_uuid, str(product.eplus_serial))
