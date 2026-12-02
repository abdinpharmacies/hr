from uuid import UUID

from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation

from odoo import SUPERUSER_ID, api, http, _
from odoo.exceptions import AccessError, LockError, ValidationError
from odoo.http import request
from odoo.modules.registry import Registry


class TransferTransport(http.Controller):
    @http.route('/ab_central_sync/v3/transfers', type='http', auth='none', methods=['POST'],
                csrf=False, save_session=False)
    def transfers(self):
        database = request.httprequest.headers.get('X-Odoo-Database', '')
        if not database or not http.db_filter([database]):
            return request.make_json_response({}, status=404)
        if not 0 < (request.httprequest.content_length or 0) <= 100_000:
            return request.make_json_response({}, status=413)
        try:
            body = request.httprequest.get_json()
            origin = str(UUID(body['origin']))
            serial = int(request.httprequest.headers.get('X-Branch-Replica', 0))
            for attempt in range(3):
                try:
                    with Registry(database).cursor() as cr:
                        env = api.Environment(cr, SUPERUSER_ID, {})
                        if ('ab_central_transfer' not in env.registry or
                                env['ab_central_sync_operation']._param('role') != 'central'):
                            raise AccessError('Unavailable')
                        replicas = env['ab_replica_db']
                        replica, user, scope = replicas._authenticate_inventory_key(request.httprequest.headers.get('Authorization'), serial)
                        replica, stores, _info = replica._inventory_connection(user, serial, origin, include_details=False, authorized_stores=scope)
                        store = stores.filtered(lambda s: s.code == body['store'])
                        if len(store) != 1 or replica.transfer_api_user_id != user or store.native_ledger_origin != origin:
                            raise AccessError('Unavailable')
                        lang = body.get('lang')
                        service = env['ab_central_transfer'].with_context(
                            lang=lang if lang in dict(env['res.lang'].get_installed()) else 'en_US',
                            allowed_company_ids=[store.company_id.id])
                        result = service._serve(store, replica, user, body)
                        return request.make_json_response({'store': store.code, 'result': result})
                except (DeadlockDetected, SerializationFailure, UniqueViolation, LockError):
                    if attempt == 2:
                        return request.make_json_response({}, status=503)
        except AccessError:
            return request.make_json_response({}, status=403)
        except ValidationError as error:
            return request.make_json_response({'message': str(error)}, status=422)
        except (ValueError, TypeError, KeyError, AttributeError):
            return request.make_json_response({'message': _('Invalid transfer request.')}, status=400)
