from types import SimpleNamespace

from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation

from odoo import http
from odoo.exceptions import AccessError, LockError, UserError
from odoo.http import request


class HandoverController(http.Controller):
    @http.route(
        '/ab_sales_cashier/v1/handover/<string:action>',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def handover(self, action):
        req = request.httprequest
        db = req.headers.get('X-Odoo-Database')
        if not db or db != request.env.cr.dbname or not http.db_filter([db]) or action not in ('confirm', 'journal'):
            return request.make_json_response({'error': 'unavailable'}, status=404)
        if not req.headers.get('Authorization', '').lower().startswith('bearer '):
            return request.make_json_response({'error': 'forbidden'}, status=403)
        if not req.content_length or req.content_length > 2_000_000:
            return request.make_json_response({'error': 'size'}, status=413)
        try:
            body = req.get_json(silent=True)
            if not isinstance(body, dict):
                raise ValueError
            env = request.env
            with env.cr.savepoint():
                replica, stores = env['ab_sales_sync_request']._scope(
                    int(req.headers.get('X-Branch-Replica', '0')), body.get('origin'),
                )
                if not env.user.has_group('ab_sales_cashier.group_handover_transport'):
                    raise AccessError('forbidden')
                store = stores.filtered(lambda s: s.code == body.get('store'))
                if len(store) != 1:
                    raise AccessError('forbidden')
                binding = SimpleNamespace(
                    replica_id=replica, origin=replica._sales_journal_origin(), user_id=env.user,
                )
                if action == 'journal':
                    result = env['ab_sales_cashier_header'].sudo()._receive_journal_entry(binding, store, body)
                elif body.get('schema') == 'journal-close-1':
                    result = env['ab_cashier_close_report'].sudo()._receive_journal_close(binding, store, body)
                elif body.get('schema') == 'journal-2':
                    result = env['ab_cashier_close_report'].sudo()._receive_report(binding, store, body)
                else:
                    result = env['ab_sales_cashier_header'].sudo()._receive_summary(binding, store, body)
            return request.make_json_response(result)
        except AccessError:
            return request.make_json_response({'error': 'forbidden'}, status=403)
        except (SerializationFailure, DeadlockDetected, UniqueViolation, LockError):
            return request.make_json_response({'error': 'retry'}, status=409)
        except (ValueError, KeyError, TypeError, AttributeError, UserError):
            return request.make_json_response({'error': 'invalid_or_stale'}, status=422)
