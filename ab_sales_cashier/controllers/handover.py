from psycopg2.errors import DeadlockDetected, SerializationFailure, UniqueViolation

from odoo import SUPERUSER_ID, api, http
from odoo.exceptions import AccessError, LockError, UserError
from odoo.http import request
from odoo.modules.registry import Registry
from ..models.handover import ReceiptsPending


class HandoverController(http.Controller):
    @http.route(
        '/ab_sales_cashier/v1/handover/<string:action>',
        type='http',
        auth='none',
        methods=['POST'],
        csrf=False,
        save_session=False,
    )
    def handover(self, action):
        req = request.httprequest
        db = req.headers.get('X-Odoo-Database')
        if not db or not http.db_filter([db]) or action not in ('wallets', 'prepare', 'confirm', 'status'):
            return request.make_json_response({'error': 'unavailable'}, status=404)
        if not req.content_length or req.content_length > 2_000_000:
            return request.make_json_response({'error': 'size'}, status=413)
        try:
            body = req.get_json(silent=True)
            if not isinstance(body, dict):
                raise ValueError
            with Registry(db).cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                binding = env['ab_central_sync_binding']._authenticate(
                    req.headers.get('Authorization', ''),
                    body.get('origin'),
                    int(req.headers.get('X-Branch-Replica', '0')),
                )
                if not binding.user_id.has_group('ab_sales_cashier.group_handover_transport'):
                    raise AccessError('forbidden')
                store = binding._stores().filtered(
                    lambda s: s.code == body.get('store') and s.active and s.allow_sale
                )
                if len(store) != 1:
                    raise AccessError('forbidden')
                result = (
                    env['ab_sales_shift_header']
                    .with_company(binding.user_id.company_id)
                    ._dispatch(binding, store, action, body)
                )
                cr.commit()
            return request.make_json_response(result)
        except AccessError:
            return request.make_json_response({'error': 'forbidden'}, status=403)
        except (SerializationFailure, DeadlockDetected, UniqueViolation, LockError):
            return request.make_json_response({'error': 'retry'}, status=409)
        except ReceiptsPending:
            return request.make_json_response({'error': 'receipts_pending'}, status=425)
        except (ValueError, KeyError, TypeError, AttributeError, UserError):
            return request.make_json_response({'error': 'invalid_or_stale'}, status=422)
