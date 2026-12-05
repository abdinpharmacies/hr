from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation
from odoo import api, http, SUPERUSER_ID, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError
from odoo.http import request
from odoo.modules.registry import Registry
from ..models.online_stock import ONLINE_ACTIONS


class ModelGateway(http.Controller):
    @http.route('/ab_central_sync/v3/<string:action>', type='http', auth='none', methods=['POST'], csrf=False, save_session=False)
    def transport(self, action):
        if action in ONLINE_ACTIONS:
            return self._http_gateway(action)
        if action != 'connection':
            return request.make_json_response({'error_code': 'unavailable'}, status=404)
        return self._http_gateway(action, inventory_probe=True)

    @http.route(['/ab_central_sync/v4/models/<string:action>', '/ab_central_sync/v4/<string:action>'], type='http', auth='none', methods=['POST'], csrf=False, save_session=False)
    def model_gateway(self, action):
        return self._http_gateway(action)

    def _http_gateway(self, action, *, inventory_probe=False):
        if request.httprequest.content_length is None or request.httprequest.content_length > 2_000_000:
            return request.make_json_response({'error_code': 'invalid_request'}, status=413)
        try:
            body = request.httprequest.get_json()
        except ValueError:
            return request.make_json_response({'error_code': 'invalid_request'}, status=400)
        result, status = self._dispatch_gateway(action, body, inventory_probe=inventory_probe)
        return request.make_json_response(result, status=status)

    @http.route('/json/2/ab_central_sync_gateway/execute', type='json2', auth='none', methods=['POST'], save_session=False)
    def json2_gateway(self, action, payload):
        if request.httprequest.content_length is None or request.httprequest.content_length > 2_000_000:
            raise ValidationError(_('Invalid request size.'))
        result, status = self._dispatch_gateway(action, payload)
        if status != 200:
            raise AccessError(_('Invalid or unauthorized synchronization request.'))
        return result

    def _dispatch_gateway(self, action, body, *, inventory_probe=False):
        database = request.httprequest.headers.get('X-Odoo-Database', '')
        if not database or not http.db_filter([database]):
            return {'error_code': 'unauthenticated'}, 403
        if not isinstance(body, dict):
            return {'error_code': 'invalid_request'}, 400
        for attempt in range(3):
            try:
                with Registry(database).cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    bindings = env['ab_central_sync_binding']
                    authenticate = bindings._authenticate_stock_lookup if action in ('sales_stock', 'store_totals') else bindings._authenticate
                    binding = authenticate(request.httprequest.headers.get('Authorization', ''), body.get('origin'), int(request.httprequest.headers.get('X-Branch-Replica', '0')))
                    if action in ONLINE_ACTIONS:
                        if binding.replica_id.central_purchase_user_id != binding.user_id:
                            return {'code': 'receipt_api_user_mismatch'}, 403
                        result = env['ab_central_sync_request']._online_stock_action(binding, action, body)
                    elif inventory_probe:
                        replica = binding.replica_id
                        if 'replica_stores' in body:
                            local = body['replica_stores']
                            expected = replica._sync_stores().filtered(lambda s: s.active and s.allow_sale)
                            if not isinstance(local, list) or not all(isinstance(s, str) for s in local) or sorted(local) != sorted(expected.mapped('code')):
                                cr.rollback()  # A failed first probe must not bind this origin.
                                return {'code': 'replica_stores_mismatch'}, 409
                        stores = binding._stores()
                        result = {'version': 2, 'authentication': 'user_api_key', 'inventory_protocol': 0,
                                  'replica_serial': replica.db_serial, 'origin': binding.origin,
                                  'stores': stores.mapped('code'),
                                  'default_store': (replica.default_sales_store_id & stores or stores[:1]).code}
                    else:
                        result = env['ab_central_sync_request']._execute(binding, action, body)
                    cr.commit()
                    return result, 200
            except (SerializationFailure, DeadlockDetected, UniqueViolation, LockError):
                if attempt == 2:
                    return {'error_code': 'retry_later'}, 503
            except AccessError:
                return {'error_code': 'forbidden'}, 403
            except (ValidationError, UserError, ValueError, TypeError, KeyError, AttributeError):
                return {'error_code': 'invalid_request'}, 400
