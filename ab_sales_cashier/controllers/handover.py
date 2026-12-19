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
                binding, store = env['ab_sales_sync_request']._cashier_sync_binding(
                    int(req.headers.get('X-Branch-Replica', '0')), body.get('origin'), body.get('store'),
                )
                journal = env['ab_sales_cashier_header'].sudo()
                if action == 'journal':
                    result = journal._receive_journal_entry(binding, store, body)
                elif body.get('schema') == 'journal-close-1':
                    result = journal._receive_journal_close(binding, store, body)
                else:
                    raise ValueError
            return request.make_json_response(result)
        except AccessError:
            return request.make_json_response({'error': 'forbidden'}, status=403)
        except (SerializationFailure, DeadlockDetected, UniqueViolation, LockError):
            return request.make_json_response({'error': 'retry'}, status=409)
        except (ValueError, KeyError, TypeError, AttributeError, UserError):
            return request.make_json_response({'error': 'invalid_or_stale'}, status=422)
