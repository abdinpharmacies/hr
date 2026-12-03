from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation
from odoo import api, http, SUPERUSER_ID, _
from odoo.exceptions import AccessError, LockError, UserError, ValidationError
from odoo.http import request
from odoo.modules.registry import Registry


class ModelGateway(http.Controller):
    @http.route(['/ab_central_sync/v4/models/<string:action>', '/ab_central_sync/v4/<string:action>'], type='http', auth='none', methods=['POST'], csrf=False, save_session=False)
    def model_gateway(self, action):
        if request.httprequest.content_length is None or request.httprequest.content_length > 2_000_000:
            return request.make_json_response({'error_code': 'invalid_request'}, status=413)
        try:
            body = request.httprequest.get_json()
        except ValueError:
            return request.make_json_response({'error_code': 'invalid_request'}, status=400)
        result, status = self._dispatch_gateway(action, body)
        return request.make_json_response(result, status=status)

    @http.route('/json/2/ab_central_sync_gateway/execute', type='json2', auth='none', methods=['POST'], save_session=False)
    def json2_gateway(self, action, payload):
        if request.httprequest.content_length is None or request.httprequest.content_length > 2_000_000:
            raise ValidationError(_('Invalid request size.'))
        result, status = self._dispatch_gateway(action, payload)
        if status != 200:
            raise AccessError(_('Invalid or unauthorized synchronization request.'))
        return result

    def _dispatch_gateway(self, action, body):
        database = request.httprequest.headers.get('X-Odoo-Database', '')
        if not database or not http.db_filter([database]):
            return {'error_code': 'unauthenticated'}, 403
        if not isinstance(body, dict):
            return {'error_code': 'invalid_request'}, 400
        for attempt in range(3):
            try:
                with Registry(database).cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    binding = env['ab_central_sync_binding']._authenticate(request.httprequest.headers.get('Authorization', ''), body.get('origin'), int(request.httprequest.headers.get('X-Branch-Replica', '0')))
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
