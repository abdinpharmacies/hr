"""Dedicated authenticated transport; no callcenter API or public ORM entrypoint."""
from psycopg2.errors import SerializationFailure, DeadlockDetected, UniqueViolation
from uuid import UUID

from odoo import api, fields, http, SUPERUSER_ID, _
from odoo.http import request
from odoo.modules.registry import Registry
from odoo.exceptions import AccessError, ValidationError, UserError, LockError
from ..models.operation import digest
from ..models.sales import REPLAY_ORIGIN


SHORTAGE_ACTIONS = ('pending_shortage', 'confirm_shortage', 'shortage_confirmation')


class CentralSync(http.Controller):
    @http.route('/ab_central_sync/v3/<string:action>', type='http', auth='none', methods=['POST'], csrf=False, save_session=False)
    def transport(self, action):
        for attempt in range(3):
            try:
                return self._dispatch(action)
            except (SerializationFailure, DeadlockDetected, UniqueViolation, LockError):
                if attempt == 2:
                    return request.make_json_response({'error': _('Retry transaction')}, status=503)

    def _dispatch(self, action):
        database = request.httprequest.headers.get('X-Odoo-Database', '')
        if action not in ('submit', 'retry', 'status', 'reconcile', 'connection', 'rollout', 'snapshot', 'live_stock', 'stock_codes', 'store_balances', 'purchase_receipts', 'pending_purchase_receipt', 'approve_purchase_receipt', *SHORTAGE_ACTIONS) or not database or not http.db_filter([database]):
            return request.make_json_response({'error': _('Unavailable endpoint')}, status=404)
        if request.httprequest.content_length is None or request.httprequest.content_length > 2_000_000:
            return request.make_json_response({'error': _('Invalid request size')}, status=413)
        try:
            payload = request.httprequest.get_json()
            if not isinstance(payload, dict):
                raise ValueError()
            origin = str(UUID(payload['origin']))
            with Registry(database).cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                Journal = env['ab_central_sync_operation'].with_context(active_test=False)
                if Journal._param('role') != 'central':
                    raise AccessError('Disabled')
                supplied = request.httprequest.headers.get('Authorization', '')
                serial = int(request.httprequest.headers.get('X-Branch-Replica', '0'))
                replica, user, scope_stores = env['ab_replica_db']._authenticate_inventory_key(supplied, serial)
                if action == 'connection' and 'replica_stores' in payload:
                    local = payload['replica_stores']
                    central = replica._sync_stores().filtered(lambda s: s.active and s.allow_sale).mapped('code')
                    if not isinstance(local, list) or any(not isinstance(c, str) for c in local) or sorted(local) != sorted(central):
                        return request.make_json_response({'code': 'replica_stores_mismatch'}, status=409)
                resolution_status = action == 'status' and payload.get('include_resolutions') is True
                replica, allowed_stores, info = replica._inventory_connection(
                    user, serial, origin, allow_legacy_ledger=action == 'rollout' or (action == 'connection' and payload.get('allow_legacy_ledger') is True),
                    include_details=action == 'connection', authorized_stores=scope_stores,
                    allow_activating=action in ('connection', 'snapshot', 'rollout'),
                    connect_live=payload.get('connect_live') if action == 'connection' else None)
                live_receipt = action in ('pending_purchase_receipt', 'approve_purchase_receipt')
                if action not in ('rollout', 'snapshot', 'live_stock', 'stock_codes', 'store_balances') and not live_receipt and not resolution_status and action not in SHORTAGE_ACTIONS:
                    replica.write({'central_last_seen': fields.Datetime.now()})
                if (live_receipt or action in SHORTAGE_ACTIONS or action == 'purchase_receipts' or payload.get('kind') == 'purchase_receipt') and replica.central_purchase_user_id != user:
                    return request.make_json_response({
                        'error': _('The API user is not assigned to purchase receipts for this replica.'),
                        'code': 'receipt_api_user_mismatch',
                    }, status=403)
                if action in ('connection', 'rollout'):
                    # Legacy responses can narrow the visible stores to native ones.
                    # Discovery also needs the still-pending stores for this authenticated replica.
                    scope = scope_stores.filtered(
                        lambda store: not store.sudo().live_replica_id)
                    rows = env['ab_inventory_rollout'].search([('replica_id','=',replica.id),
                        ('store_id','in',scope.ids), '|', ('writer_id','=',user.id),
                        '&', ('writer_id','=',False), ('seed_digest','!=',False)])
                    reports = payload.get('rollout_reports', {})
                    info['rollouts'] = {}
                    errors = payload.get('rollout_errors', {})
                    starts = payload.get('start_fresh', [])
                    proofs = payload.get('fresh_proofs', {})
                    if (not isinstance(starts, list) or not isinstance(proofs, dict)
                            or (set(starts) | proofs.keys()) - set(rows.filtered('seed_digest').store_id.mapped('code'))
                            or (starts or proofs) and action != 'rollout'):
                        raise AccessError('Store unavailable')
                    if (not isinstance(reports, dict) or not isinstance(errors, dict)
                            or (reports.keys() | errors.keys()) - set(rows.store_id.mapped('code'))):
                        raise AccessError('Store unavailable')
                    if action == 'connection' and 'replica_stores' in payload:
                        # Opening reviews are handled by the rollout endpoint. A sibling's
                        # unfinished review must not block the selected store from selling.
                        rows = rows.filtered(lambda row: row.state == 'ready' and row.store_id in allowed_stores)
                    for row in rows:
                        code = row.store_id.code
                        if row.origin and row.origin != origin:
                            if action != 'rollout':
                                raise AccessError('Branch identity mismatch')
                            if row.conflicting_origin != origin:
                                row._update_status(conflicting_origin=origin, issue=_('Conflicting branch database identity.'))
                            continue
                        if row.ticket and action == 'connection' and payload.get('rollout_version') != 1:
                            raise ValidationError(_('Upgrade branch synchronization before activating this store.'))
                        if code in errors and row.state != 'ready':
                            if not isinstance(errors[code], str):
                                raise ValueError()
                            row._update_status(issue=errors[code][:1000])
                        if code in starts and row.state == 'waiting':
                            try:
                                with cr.savepoint():
                                    row.with_company(row.store_id.company_id)._start_fresh(user, origin)
                            except ValidationError as exc:
                                row._update_status(issue=str(exc))
                        if code in proofs:
                            row._ack_fresh(origin, proofs[code])
                        if code in reports and row.seed_digest:
                            raise ValidationError(_('Waiting for the fresh branch to download central stock.'))
                        if code in reports:
                            entry = reports[code]
                            row._checkin(origin, entry['report'], entry.get('proof'))
                        info['rollouts'][code] = {'state':row.state, 'ticket':row.ticket, 'fresh_seed':bool(row.seed_digest),
                                                  'origin':row.origin, 'issue':row.issue,
                                                  'verified_digest':row.expected if row.state == 'ready' else False}
                    cr.commit()
                    return request.make_json_response(info)
                if not isinstance(payload.get('store'), str):
                    raise AccessError('Store forbidden')
                store = allowed_stores.filtered(lambda store: store.code == payload['store'])
                if len(store) != 1:
                    raise AccessError('Store unavailable')
                if store.rollout_id and store.rollout_id.state != 'ready' and action != 'snapshot':
                    raise ValidationError(_('Awaiting verified branch opening stock.'))
                if action == 'store_balances':
                    if store.company_id not in user.company_ids or store.native_ledger_origin != origin:
                        raise AccessError('Store unavailable')
                    codes = payload.get('codes')
                    if (set(payload) != {'origin', 'store', 'codes'} or not isinstance(codes, list)
                            or len(codes) != 1 or not isinstance(codes[0], str) or not codes[0]):
                        raise ValueError()
                    report = env['ab_sales_stock_allocation']._pos_chain_availability(user.company_ids, codes[0])
                    return request.make_json_response(dict(report, store=store.code, origin=origin))
                if action in SHORTAGE_ACTIONS:
                    if store.company_id not in user.company_ids:
                        raise AccessError('Store unavailable')
                    shortages = env['ab_sales_stock_shortage'].with_user(user).sudo().with_context(
                        allowed_company_ids=user.company_ids.ids)
                    lang = payload.get('lang')
                    if isinstance(lang, str) and lang in dict(env['res.lang'].get_installed()):
                        shortages = shortages.with_context(lang=lang)
                    result = shortages._branch_request(action, store, replica, origin, payload)
                    return request.make_json_response(dict(result, store=store.code))
                if action in ('live_stock', 'stock_codes'):
                    if store.sudo().live_replica_id != replica or store.sudo().native_ledger_origin != origin:
                        raise AccessError('Store unavailable')
                    if action == 'stock_codes':
                        groups = env['ab_inventory']._read_group(
                            [('store_id', '=', store.id), ('status', '=', 'saved')], ['source_id'], ['qty:sum'],
                            having=[('qty:sum', '>', 0)])
                        sources = env['ab_product_source'].browse([source.id for source, _qty in groups])
                        result = {'codes': sources.product_id.mapped('code')}
                    else:
                        codes = payload.get('codes')
                        if not isinstance(codes, list) or len(codes) > 200 or any(not isinstance(c, str) for c in codes):
                            raise ValueError()
                        products = env['ab_product'].search([('code', 'in', codes), ('is_service', '=', False)])
                        batches = env['ab_sales_stock_allocation']._source_rows_by_product(store, products) if products else {}
                        result = {'products': {p.code: {
                            'units': p._rollout_unit_signature(),
                            'batches': [dict(row, expiry=fields.Date.to_string(row['expiry']) if row['expiry'] else False)
                                        for row in batches[p.id]]} for p in products}}
                        if not codes:
                            lock = env['ab_stock_integration_lock'].search([('store_id', '=', store.id)], limit=1)
                            result['balance_version'] = [lock.revision, str(fields.Date.context_today(store))]
                    return request.make_json_response(dict(result, store=store.code, origin=origin))
                if action == 'snapshot':
                    if store.live_replica_id and (store.live_replica_id != replica or store.native_ledger_origin != origin):
                        raise AccessError('Store unavailable')
                    # Each page sees one committed ledger and journal in Odoo's repeatable-read transaction.
                    result = Journal._central_stock_snapshot(
                        store, origin, payload.get('after', 0), payload.get('codes'),
                        conditional=payload.get('conditional') is True, previous=payload.get('previous'))
                    return request.make_json_response(result)
                if live_receipt:
                    if 'ab_purchase_header' not in env.registry or not store.sudo().native_ledger_origin:
                        raise AccessError(_('Purchase receipts are unavailable.'))
                    if action == 'pending_purchase_receipt':
                        result = self._pending_receipt(env, store, payload)
                    else:
                        actor_env = api.Environment(cr, user.id, {'allowed_company_ids': user.company_ids.ids})
                        _invoice, state = self._receive_purchase(actor_env, store, replica, payload)
                        result = {'store': store.code, 'key': payload['receipt_key'], 'state': state}
                        cr.commit()
                    return request.make_json_response(result)
                if store.sudo().native_ledger_origin:
                    store.lock_for_update()
                else:
                    env['ab_inventory_process']._lock_stores([store.id])
                base = [('direction', '=', 'in'), ('origin', '=', origin), ('store_id', '=', store.id)]
                if action in ('submit', 'retry') and store.sudo().native_ledger_origin:
                    if type(payload.get('serial')) is not int or payload['serial'] <= store.native_ledger_start_serial:
                        raise ValidationError(_('This operation predates the store cutover.'))
                if action == 'purchase_receipts':
                    after = payload.get('after', 0)
                    if type(after) is not int or after < 0 or 'ab_purchase_header' not in env.registry:
                        raise ValidationError(_('Purchase receipts are unavailable.'))
                    invoices = env['ab_purchase_header'].search([
                        ('id', '>', after), ('store_id', '=', store.id),
                        ('status', '=', 'pending'), ('branch_receipt_key', '!=', False),
                    ], order='id', limit=51)
                    items = [invoice.with_context(lang='en_US')._branch_receipt_details() for invoice in invoices[:50]]
                    result = {'store': store.code, 'receipts': [
                        dict(item, revision=digest(item)) for item in items],
                        'next': invoices[49].id if len(invoices) == 51 else False}
                elif action == 'reconcile':
                    after = payload.get('after', 0)
                    high = payload.get('high_water', 0)
                    if type(after) is not int or type(high) is not int or not 0 <= after <= high:
                        raise ValueError()
                    end = min(high, after + 1000)
                    rows = Journal.search(fields.Domain(base + [('serial', '>', after), ('serial', '<=', end)]))
                    seen = set(rows.mapped('serial'))
                    result = {'through': end, 'missing': [n for n in range(after + 1, end + 1) if n not in seen],
                              'failed': rows.filtered(lambda op: op.state != 'accepted').mapped('serial')}
                else:
                    token = str(UUID(payload['token']))
                    operation = Journal.search(fields.Domain(base + [('token', '=', token)]), limit=1)
                    if operation and operation.kind == 'purchase_receipt' and replica.central_purchase_user_id != user:
                        raise AccessError(_('The API user is not assigned to purchase receipts for this replica.'))
                    if action in ('submit', 'retry'):
                        if not isinstance(payload.get('source_document'), str) or not payload['source_document']:
                            raise ValueError()
                        if payload.get('version') != 3 or type(payload.get('serial')) is not int or payload['serial'] <= 0:
                            raise ValueError()
                        fingerprint = digest(payload)
                        if operation and operation.payload_hash != fingerprint:
                            raise ValidationError('Operation identity has different content')
                        if not operation:
                            if Journal.search_count(fields.Domain(base + ['|', ('serial', '=', payload['serial']), '&', ('kind', '=', payload['kind']), ('source_document', '=', payload['source_document'])]), limit=1):
                                raise ValidationError('Serial or business event already belongs to another operation')
                            operation = Journal.create({'origin': origin, 'token': token, 'store_id': store.id,
                                'serial': payload['serial'], 'kind': payload['kind'], 'direction': 'in',
                                'payload': payload, 'payload_hash': fingerprint})
                        if action == 'retry' and operation.state == 'rejected':
                            if payload.get('version') != 3:
                                raise ValidationError(_('Legacy operations require reconciliation before retry.'))
                            operation.write({'state': 'retryable', 'error': False})
                        ordered = payload.get('version') == 3 or Journal.search_count(fields.Domain(base + [('serial', '<', operation.serial), ('state', '=', 'accepted')])) == operation.serial - 1
                        if operation.state in ('queued', 'retryable') and not ordered:
                            operation.write({'state': 'retryable', 'error': _('Earlier process serials must be accepted first.')})
                        if operation.state in ('queued', 'retryable') and ordered:
                            try:
                                with cr.savepoint():
                                    result = self._apply_as_inventory_writer(env, operation, user, replica, payload, store, token)
                                    operation.write({'state': 'accepted', 'result': result, 'error': False, 'accepted_at': fields.Datetime.now(),
                                                     'document_model': result['model'], 'document_id': result['id']})
                            except LockError:
                                raise
                            except (AccessError, ValidationError, UserError) as error:
                                operation.write({'state': 'retryable' if operation._dependency_pending() else 'rejected', 'error': str(error)})
                            operation.write({'attempts': operation.attempts + 1, 'history': ((operation.history or []) + [{'at': str(fields.Datetime.now()), 'state': operation.state, 'inventory_writer_id': user.id}])[-50:]})
                    result = {'token': token, 'state': operation.state if operation else 'not_found',
                              'payload_hash': operation.payload_hash if operation else False,
                              'result': operation.result if operation else False,
                              'message': operation.error if operation else False}
                    if resolution_status:
                        if (operation and operation.kind == 'sale' and operation.state == 'accepted'
                                and operation.payload_hash == payload.get('payload_hash')):
                            result['resolved_quantities'] = operation._confirmed_shortage_quantities()
                        return request.make_json_response(result)
                failed = Journal.search(fields.Domain(base + [('state', '!=', 'accepted')]), order='serial', limit=1)
                replica.write({'central_backlog': Journal.search_count(fields.Domain(base + [('state', '!=', 'accepted')])),
                               'central_error': failed.error if failed else False})
                cr.commit()
            return request.make_json_response(result)
        except LockError:
            raise
        except (AccessError, ValidationError, UserError, ValueError, KeyError, TypeError):
            return request.make_json_response({'error': _('Invalid or unauthorized synchronization request')}, status=403)

    def _pending_receipt(self, env, store, payload):
        anchor = payload.get('cursor', 0)
        direction = payload.get('direction', 'next')
        if type(anchor) is not int or anchor < 0 or direction not in ('next', 'previous', 'refresh'):
            raise ValidationError(_('Invalid purchase receipt.'))
        invoices = env['ab_purchase_header'].with_context(lang='en_US')
        pending = [('store_id', '=', store.id), ('status', '=', 'pending'), ('branch_receipt_key', '!=', False)]
        result = {'store': store.code, 'pending_count': invoices.search_count(pending)}
        if payload.get('count_only') is True:
            return result
        operator, order = {'previous': ('<', 'id desc'), 'next': ('>', 'id'), 'refresh': ('>=', 'id')}[direction]
        invoice = invoices.search(pending + [('id', operator, anchor)], order=order, limit=1)
        if not invoice and anchor:
            # Another till may have received the last invoice on this side of the cursor.
            operator, order = ('>=', 'id') if direction == 'previous' else ('<=', 'id desc')
            invoice = invoices.search(pending + [('id', operator, anchor)], order=order, limit=1)
        result.update(receipt=False, previous=False, next=False)
        if invoice:
            item = invoice._branch_receipt_details()
            result.update(receipt=dict(item, revision=digest(item), cursor=invoice.id),
                          previous=bool(invoices.search_count(pending + [('id', '<', invoice.id)], limit=1)),
                          next=bool(invoices.search_count(pending + [('id', '>', invoice.id)], limit=1)))
        return result

    def _receive_purchase(self, env, store, replica, payload):
        key = str(UUID(payload['receipt_key']))
        revision = payload.get('revision')
        actor = payload.get('actor')
        if (not isinstance(revision, str) or len(revision) != 64
                or not isinstance(actor, str) or not actor.strip()):
            raise ValidationError(_('Invalid purchase receipt.'))
        invoice = env['ab_purchase_header'].sudo().with_context(lang='en_US').search([
            ('store_id', '=', store.id), ('branch_receipt_key', '=', key)], limit=1)
        if not invoice:
            return invoice, 'unavailable'
        if invoice.status == 'saved':
            return invoice, 'already_received'
        if invoice.status != 'pending':
            return invoice, 'unavailable'
        store.lock_for_update(allow_referencing=True)
        invoice._lock_submission_rows(invoice)
        if digest(invoice._branch_receipt_details()) != revision:
            return invoice, 'changed'
        invoice._post_branch_receipt({'revision': revision, 'actor': actor, 'replica': replica.db_serial,
                                      'api_user_id': env.uid, 'employee': payload.get('employee') or False})
        return invoice, 'received'

    @http.route(['/ab_central_sync/v1/<string:action>', '/ab_central_sync/v2/<string:action>'], type='http', auth='none', methods=['POST'], csrf=False, save_session=False)
    def obsolete(self, action):
        return request.make_json_response({'error': _('Upgrade this branch to inventory protocol 3.')}, status=426)

    def _apply_as_inventory_writer(self, env, operation, user, replica, payload, store, token):
        if store not in user._central_inventory_stores(replica):
            raise AccessError(_('The API user has no inventory access to this branch.'))
        actor_env = api.Environment(env.cr, user.id, {'allowed_company_ids': user.company_ids.ids})
        # This server-only ContextVar cannot be supplied through an ORM RPC context.
        origin_token = REPLAY_ORIGIN.set(dict(payload, replica_serial=replica.db_serial,
            inventory_writer_id=user.id, inventory_store_id=store.id, inventory_replica_id=replica.id))
        replay_session = False
        try:
            if payload['kind'] == 'purchase_receipt':
                key = str(UUID(payload['receipt_key']))
                if ('ab_purchase_header' not in env.registry or not payload.get('actor')
                        or payload['source_document'] != key + '/' + payload['revision']):
                    raise ValidationError(_('Invalid purchase receipt.'))
                invoice, state = self._receive_purchase(actor_env, store, replica, payload)
                if state == 'changed':
                    raise ValidationError(_('The purchase receipt changed. Refresh the branch window.'))
                if state == 'unavailable':
                    raise ValidationError(_('This invoice is unavailable for receipt.'))
                return {'model': invoice._name, 'id': invoice.id, 'receipt_key': key,
                        'product_codes': sorted(set(invoice.line_ids.product_id.mapped('code')))}
            if payload['kind'] != 'sale_cancel' and 'ab_employee_access_sales_pos_session' in env.registry:
                employee_ref = payload.get('actor_employee') or payload.get('header', {}).get('employee_id')
                employee_id = operation._resolve('ab_hr_employee', employee_ref)
                if not employee_id:
                    raise ValidationError(_('Replicate the bill employee and profile before synchronization.'))
                profile = env['ab_employee_access'].search(fields.Domain('employee_id', '=', employee_id), limit=2)
                if len(profile) != 1:
                    employee = env['ab_hr_employee'].browse(employee_id)
                    raise ValidationError(_(
                        'Central needs one POS access profile for employee %(employee)s to synchronize store %(store)s.',
                        employee=employee.accid or employee.display_name, store=store.code,
                    ))
                if not profile._is_store_allowed_for_pos(store):
                    raise AccessError(_('The employee session must belong to this service user and store.'))
                # Preserve the branch employee on the mirrored bill. The authenticated
                # replica sales scope authorizes this transport.
                replay_session = env['ab_employee_access_sales_pos_session'].create({
                    'employee_id': employee_id, 'profile_id': profile.id,
                    'role_id': profile.pos_role_id.id, 'service_user_id': user.id,
                    'store_id': store.id, 'device_uid': 'central-api:' + token,
                    'device_name': _('Central Synchronization'),
                })
                actor_env = api.Environment(env.cr, user.id, dict(actor_env.context,
                    ab_central_sync_employee=(employee_ref, employee_id), **{name: replay_session.session_token for name in ('native_pos_hr_token',
                        'ab_return_session_token', 'native_cashier_session_token')}))
            actor_env['ab_sales_backend']._check_store(store.id)
            return operation._apply(actor_env['ab_sales_header'])
        finally:
            try:
                if replay_session:
                    replay_session.close_session()
            finally:
                REPLAY_ORIGIN.reset(origin_token)
