import logging
from uuid import UUID

from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation

from odoo import SUPERUSER_ID, api, http, _
from odoo.exceptions import AccessError, LockError, ValidationError
from odoo.http import request
from odoo.modules.registry import Registry


_logger = logging.getLogger(__name__)


class TransferDenied(AccessError):
    """A store authorization failure with a public reason code."""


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
                denial = 'transfer_unavailable'
                user_id = None
                try:
                    with Registry(database).cursor() as cr:
                        env = api.Environment(cr, SUPERUSER_ID, {})
                        if ('ab_central_transfer' not in env.registry or
                                'ab_central_sync_operation' not in env.registry or
                                env['ab_central_sync_operation']._param('role') != 'central'):
                            raise AccessError('Unavailable')
                        replicas = env['ab_replica_db']
                        denial = 'transfer_auth'
                        replica, user, scope = replicas._authenticate_inventory_key(request.httprequest.headers.get('Authorization'), serial)
                        user_id = user.id
                        store = scope.filtered(lambda s: s.code == body['store'])
                        if len(store) != 1:
                            raise TransferDenied('transfer_store_scope')
                        if not store.native_ledger_origin:
                            raise TransferDenied('transfer_no_ledger')
                        if store.native_ledger_origin != origin:
                            raise TransferDenied('transfer_origin')
                        denial = 'transfer_enrollment'
                        replica, stores, _info = replica._inventory_connection(
                            user, serial, origin, include_details=False, authorized_stores=scope)
                        if store not in stores:
                            raise TransferDenied(denial)
                        denial = 'transfer_access'
                        lang = body.get('lang')
                        service = env['ab_central_transfer'].with_context(
                            lang=lang if lang in dict(env['res.lang'].get_installed()) else 'en_US',
                            allowed_company_ids=[user.company_id.id])
                        result = service._serve(store, replica, user, body)
                        return request.make_json_response({'store': store.code, 'result': result})
                except (DeadlockDetected, SerializationFailure, UniqueViolation, LockError):
                    if attempt == 2:
                        return request.make_json_response({}, status=503)
        except AccessError as error:
            code = str(error) if isinstance(error, TransferDenied) else denial
            _logger.info("Transfer access denied: replica=%s api_user=%s check=%s (%s)",
                         serial, user_id, code, error)
            return request.make_json_response({'code': code}, status=403)
        except ValidationError as error:
            return request.make_json_response({'message': str(error)}, status=422)
        except (ValueError, TypeError, KeyError, AttributeError):
            return request.make_json_response({'message': _('Invalid transfer request.')}, status=400)
