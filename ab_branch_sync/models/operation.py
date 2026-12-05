"""Durable transport journal. Business effects stay in the existing sales models."""
import hashlib
import json
import logging
import uuid
from urllib.parse import urlsplit
from datetime import timedelta

import requests
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import AccessError, ConcurrencyError, ValidationError

_logger = logging.getLogger(__name__)


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class CentralOperation(models.Model):
    _name = 'ab_branch_sync_operation'
    _description = 'Branch Synchronization Operation'
    _order = 'id desc'
    _rec_name = 'token'

    active = fields.Boolean(default=True)
    token = fields.Char(required=True, readonly=True, index=True)
    origin = fields.Char(required=True, readonly=True, index=True)
    direction = fields.Selection([('out', 'Outgoing'), ('in', 'Incoming')], required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict')
    serial = fields.Integer(required=True, readonly=True)
    kind = fields.Selection([(x, x.replace('_', ' ').title()) for x in
                             ('sale', 'sale_settle', 'return', 'return_settle', 'sale_cancel', 'purchase_receipt')], required=True, readonly=True)
    state = fields.Selection([(x, x.title()) for x in
                              ('queued', 'processing', 'accepted', 'retryable', 'uncertain', 'rejected')], default='queued', readonly=True)
    payload = fields.Json(required=True, readonly=True)
    payload_hash = fields.Char(required=True, readonly=True)
    result = fields.Json(readonly=True)
    accepted_at = fields.Datetime(readonly=True)
    attempts = fields.Integer(readonly=True)
    next_retry = fields.Datetime(readonly=True)
    error = fields.Text(readonly=True)
    history = fields.Json(readonly=True)
    reconciliation = fields.Json(readonly=True)
    source_document = fields.Char(readonly=True, index=True)
    document_model = fields.Char(readonly=True)
    document_id = fields.Integer(readonly=True)
    _business_event = models.Constraint('UNIQUE(direction, origin, store_id, kind, source_document)', 'This business event already has a synchronization operation.')
    _identity = models.Constraint('UNIQUE(direction, origin, token)', 'Operation identity already exists.')
    _serial = models.Constraint('UNIQUE(direction, origin, store_id, serial)', 'Process serial already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_('The synchronization service maintains the journal.'))
        vals_list = [dict(vals, source_document=vals.get('payload', {}).get('source_document')) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su or {'token', 'origin', 'direction', 'store_id', 'serial', 'kind', 'payload', 'payload_hash', 'source_document'} & vals.keys():
            raise AccessError(_('Operation payloads and identities are immutable.'))
        return super().write(vals)

    def action_archive(self):
        if not self.env.user.has_group('ab_branch_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        if any(operation.state != 'accepted' for operation in self):
            raise ValidationError(_('Only accepted operations can be archived.'))
        return super(CentralOperation, self.sudo()).action_archive()

    def action_unarchive(self):
        if not self.env.user.has_group('ab_branch_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        return super(CentralOperation, self.sudo()).action_unarchive()

    def unlink(self):
        raise AccessError(_('Archive synchronization operations instead of deleting them.'))

    @api.model
    def _param(self, key, default=False):
        if key == 'role':
            return 'branch'
        value = self.env['ir.config_parameter'].sudo().get_param('ab_central_branch_connection.' + key, default)
        if key == 'api_key' and isinstance(value, str) and value.startswith('fernet:'):
            from odoo.addons.ab_odoo_connect.json2 import decrypt_secret
            return decrypt_secret(value)
        return value

    @api.model
    def _uses_central(self, store, role=None):
        if not store or (role and role != 'branch'):
            return False
        replica = self.env['ab_replica_db'].get_current_from_config()
        return bool(replica and store in replica._sync_stores())

    def _is_live_store(self, store):
        return bool(store and store.code in json.loads(self._param('live_stores', '[]')))

    def _offline_snapshot_scope(self, store):
        floor = json.loads(self._param('cutover_serials', '{}')).get(store.code, 0)
        return digest([self._param('origin'), self._param('replica_scope'), store.code, floor])

    def _connect_store(self, store):
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        latest = self.sudo().with_context(active_test=False).search([
            ('direction', '=', 'out'), ('origin', '=', origin), ('store_id', '=', store.id)],
            order='serial desc', limit=1)
        return self._request('connection', {'origin': origin, 'connect_live': {store.code: latest.serial or 0}})

    def _ensure_store_connection(self, store, *, reconnect=False):
        """Connect on the first authorized POS or API operation for the selected store."""
        if not reconnect:
            try:
                self._check_enrolled_store(store)
                return False
            except ValidationError:
                pass
        replica = self.env['ab_replica_db'].get_current_from_config()
        if not replica or store not in replica._sync_stores():
            raise ValidationError(_('Configure this branch replica before connecting.'))
        with self.env.cr.savepoint():
            replica.lock_for_update(allow_referencing=True)
            try:
                info = self._connect_store(store)
                if store.code not in info.get('stores', []):
                    raise ValidationError(_('Central connection details do not match this branch.'))
                if not self._save_connection(info):
                    raise ValidationError(self._legacy_connection_message(store.code))
                self._refresh_snapshots(store_ids=store.ids if self._is_live_store(store) else None)
                self._check_enrolled_store(store)
            except requests.HTTPError as error:
                if error.response is not None and error.response.status_code == 409:
                    raise ValidationError(_('The replica sales stores differ between branch and central.')) from error
                if error.response is not None and error.response.status_code < 500:
                    raise ValidationError(_('Central rejected the connection. Check branch synchronization settings.')) from error
                raise ValidationError(_('Download the central stock snapshot before selling this product.')) from error
            except requests.RequestException as error:
                raise ValidationError(_('Download the central stock snapshot before selling this product.')) from error
        return True

    def _live_request(self, store, action='live_stock', codes=None):
        self._check_enrolled_store(store)
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        try:
            result = self._request(action, {'origin': origin, 'store': store.code, 'codes': codes or []})
        except (requests.RequestException, ValueError) as error:
            raise ValidationError(_('Central connection failed.')) from error
        if result.get('origin') != origin or result.get('store') != store.code:
            raise ValidationError(_('Invalid central connection response.'))
        return result

    def _live_document_operation(self, document, kind):
        return self.sudo().with_context(active_test=False).search([
            ('direction', '=', 'out'), ('origin', '=', self._param('origin')), ('store_id', '=', document.store_id.id),
            ('kind', '=', kind), ('document_model', '=', document._name), ('document_id', '=', document.id)], limit=1)

    def _check_central_rejection(self, document, kind):
        if self._is_live_store(document.store_id):
            op = self._live_document_operation(document, kind)
            if op.state == 'rejected':
                raise ValidationError(op.error or _('Central rejected the synchronization request.'))

    @api.model
    def _enqueue(self, document, kind, payload):
        if not self._uses_central(document.store_id, 'branch'):
            return
        if kind == 'sale' and not document.native_submitted:
            return
        self._check_enrolled_store(document.store_id)
        document.check_access('read')
        store = document.store_id
        store.lock_for_update(allow_referencing=True)
        previous = self.sudo().with_context(active_test=False).search(fields.Domain([('direction', '=', 'out'), ('document_model', '=', document._name), ('document_id', '=', document.id), ('kind', '=', kind)]), limit=1)
        if previous:
            return previous
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        code = 'ab_branch_sync.%s.%s' % (origin, store.id)
        Sequence = self.env['ir.sequence'].sudo()
        sequence = Sequence.search(fields.Domain([('code', '=', code)]), limit=1)
        if not sequence:
            sequence = Sequence.create({'name': code, 'code': code, 'implementation': 'no_gap', 'company_id': False})
        serial = int(sequence.next_by_id())
        token = str(uuid.uuid4())
        if kind not in ('sale_cancel', 'purchase_receipt') and 'ab_employee_access_sales_pos_api' in self.env.registry:
            session_token = next((self.env.context.get(key) for key in ('native_pos_hr_token', 'ab_return_session_token', 'native_cashier_session_token') if self.env.context.get(key)), False)
            session = self.env['ab_employee_access_sales_pos_api']._get_session(session_token, states=['active'])
            from .sales import reference
            payload['actor_employee'] = reference(session.employee_id)
        payload.update(version=3, origin=origin, token=token, serial=serial, kind=kind,
                       store=store.code, actor=self.env.user.login,
                       occurred_at=fields.Datetime.to_string(fields.Datetime.now()))
        operation = self.sudo().create(dict(token=token, origin=origin, serial=serial, kind=kind,
            store_id=store.id, direction='out', payload=payload, payload_hash=digest(payload),
            document_model=document._name, document_id=document.id))
        registry, operation_id = self.env.registry, operation.id
        def deliver():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, {})
                    env[self._name].browse(operation_id)._deliver()
                    cr.commit()
            except Exception:
                # The original transaction is already durable. Never log payloads or secrets.
                _logger.warning('Central delivery deferred for operation %s', operation_id)
        self.env.cr.postcommit.add(deliver)
        return operation

    def _opening_status_message(self, states):
        messages = []
        for code, row in states.items():
            if row['state'] == 'ready':
                continue
            reason = row.get('issue')
            if not reason:
                if row['state'] == 'waiting' and not row.get('fresh_seed'):
                    reason = _('Awaiting check-in. For a fresh branch, finalize the opening seed on central.')
                elif row['state'] == 'snapshot':
                    reason = _('Central is waiting for the branch to acknowledge its opening snapshot.')
                elif row['state'] == 'review':
                    reason = _('Review the cutoff and validate the opening on central.')
                elif row['state'] == 'validated':
                    reason = _('The opening is validated. Activate the branch on central.')
                else:
                    reason = _('Awaiting verified branch opening stock.')
            messages.append(_('Store %(code)s: %(reason)s', code=code, reason=reason))
        return '\n'.join(messages)

    def _legacy_connection_message(self, store_code=None):
        states = self._rollout_states()
        if store_code in states and states[store_code]['state'] != 'ready':
            return self._opening_status_message({store_code: states[store_code]})
        if not store_code and any(row['state'] != 'ready' for row in states.values()):
            return _('Awaiting verified branch opening stock.')
        return _('Connected to central. Stock synchronization is unavailable while central uses the legacy ledger.')

    def _request(self, action, body, credential=None):
        if action not in ('connection', 'rollout') and self._param('inventory_protocol') == '0':
            raise ValidationError(self._legacy_connection_message(body.get('store')))
        url = str(self._param('url', '')).rstrip('/')
        key, database = credential or self._param('api_key'), self._param('database')
        endpoint = urlsplit(url)
        if (endpoint.scheme not in ('http', 'https') or not endpoint.hostname
                or endpoint.username is not None or endpoint.password is not None
                or endpoint.query or endpoint.fragment or not key or not database):
            raise ValidationError(_('Configure a central HTTP or HTTPS URL, database, and API key.'))
        replica = self.env['ab_replica_db'].get_current_from_config()
        if not replica:
            raise ValidationError(_('Configure this branch replica before connecting.'))
        if action == 'connection':
            body = dict(body, allow_legacy_ledger=True, rollout_version=1, replica_stores=replica._connection_store_codes())
        # Keep checkout and pre-login checks responsive during a network outage.
        probe = (action == 'status' or (action == 'connection' and 'connect_live' not in body)
                 or (action == 'live_stock' and not body.get('codes')))
        timeout = (2, 3) if probe else (5, 20)
        response = requests.post(url + '/ab_central_sync/v3/' + action,
            headers={'Authorization': 'Bearer ' + key, 'X-Odoo-Database': database, 'X-Branch-Replica': str(replica.db_serial)},
            json=body, timeout=timeout, allow_redirects=False, verify=False)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get('error'):
            raise ValidationError(_('Central rejected the synchronization request.'))
        return result

    def _deliver(self, force_retry=False, refresh_stock=True):
        self.ensure_one()
        floors = json.loads(self._param('cutover_serials', '{}'))
        if self.origin == self._param('origin') and self.serial <= floors.get(self.store_id.code, 0):
            return
        if self.payload.get('version') != 3 or self._param('inventory_protocol') == '0':
            return
        if self._param('role') != 'branch' or self.direction != 'out' or self.state == 'accepted' or (self.state == 'rejected' and not force_retry):
            return
        # A repurposed branch keeps its historical journal, but must never replay
        # a previous branch's operations using the new replica credentials.
        if (not self._param('authorized') or self.origin != self._param('origin')
                or self.origin != self.env['ir.config_parameter'].sudo().get_param('database.uuid')
                or self.store_id.code not in json.loads(self._param('stores', '[]'))
                or not self._uses_central(self.store_id, 'branch')):
            return
        rollout = self._rollout_states().get(self.store_id.code, {})
        if rollout.get('fresh_seed') and rollout['state'] != 'ready':
            return
        if not self.try_lock_for_update(allow_referencing=True):
            return
        self.invalidate_recordset()
        if self.state == 'accepted' or (self.state == 'rejected' and not force_retry):
            return
        now = fields.Datetime.now()
        try:
            query = {k: self.payload[k] for k in ('origin', 'token', 'store')}
            query['payload_hash'] = self.payload_hash
            result = self._request('status', query)
            if force_retry and result.get('state') == 'rejected':
                result = self._request('retry', self.payload)
            elif result.get('state') == 'not_found' or result.get('state') == 'retryable':
                result = self._request('submit', self.payload)
            if result.get('payload_hash') != self.payload_hash or result.get('token') != self.token or result.get('state') not in ('accepted', 'rejected', 'retryable'):
                raise ValidationError(_('Invalid central acknowledgment.'))
            values = {'state': result['state'], 'result': result, 'error': result.get('message', False)}
        except (requests.RequestException, ValueError, ValidationError):
            values = {'state': 'uncertain', 'error': _('Delivery could not be confirmed; status will be checked before replay.')}
        if values['state'] == 'accepted':
            values['accepted_at'] = now
        values.update(attempts=self.attempts + 1, next_retry=now + timedelta(minutes=1),
                      history=((self.history or []) + [{'at': str(now), 'state': values['state']}])[-50:])
        self.sudo().write(values)
        if refresh_stock and self.kind == 'purchase_receipt' and values['state'] == 'accepted':
            # A receipt queued by an older branch can still finish delivery.
            codes = (result.get('result') or {}).get('product_codes', [])
            for start in range(0, len(codes), 200):
                self._try_refresh_snapshots(store_ids=self.store_id.ids, product_codes=codes[start:start + 200])
        if values['state'] == 'uncertain':
            self.env['ir.config_parameter'].sudo().set_param('ab_central_branch_connection.connection_status', 'attention')
        if refresh_stock and values['state'] == 'accepted' and self.kind in ('sale', 'return', 'sale_cancel'):
            document = self.env[self.document_model].sudo().browse(self.document_id).exists()
            codes = document.line_ids.product_id.filtered(lambda product: not product.is_service).mapped('code') if document else []
            if codes:
                self._try_refresh_snapshots(store_ids=self.store_id.ids, product_codes=codes)

    @api.model
    def _post_cutover_domain(self):
        domain = fields.Domain.TRUE
        origin = self._param('origin')
        for code, floor in json.loads(self._param('cutover_serials', '{}')).items():
            domain &= ~(fields.Domain('origin', '=', origin) & fields.Domain('store_id.code', '=', code)
                        & fields.Domain('serial', '<=', floor))
        return domain

    @api.model
    def _cron_retry(self):
        if self._param('role') != 'branch' or self._param('inventory_protocol') == '0':
            return
        operations = self.sudo().search(self._post_cutover_domain() & fields.Domain([('direction', '=', 'out'), ('state', 'in', ['queued', 'uncertain', 'retryable']),
            '|', ('next_retry', '=', False), ('next_retry', '<=', fields.Datetime.now())]), order='serial,id')
        for operation in operations.filtered(lambda op: op.payload.get('version') == 3)[:100]:
            operation._deliver()
            self.env['ir.cron']._commit_progress(1)
        if self._param('connection_status') != 'connected':
            self._try_refresh_snapshots()

    def action_reconcile(self):
        if not self.env.user.has_group('ab_branch_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        for operation in self.filtered(lambda op: op.direction == 'out'):
            latest = self.sudo().search(fields.Domain([('origin', '=', operation.origin), ('store_id', '=', operation.store_id.id), ('direction', '=', 'out')]), order='serial desc', limit=1)
            report = operation._request('reconcile', {'origin': operation.origin, 'store': operation.payload['store'], 'high_water': latest.serial, 'after': max(0, operation.serial - 1)})
            operation.sudo().write({'reconciliation': report})
        return True

    def action_retry(self):
        if not self.env.user.has_group('ab_branch_sync.group_manager'):
            raise AccessError(_('Synchronization manager access is required.'))
        self.check_access('write')
        if any(op.payload.get('version') != 3 for op in self if op.state != 'accepted'):
            raise ValidationError(_('Legacy operations require reconciliation before retry.'))
        for operation in self.filtered(lambda op: op.direction == 'out'):
            self.env['ab_sales_backend']._check_store(operation.store_id.id)
            operation.sudo()._deliver(force_retry=True)
        failed = self.filtered(lambda op: op.state != 'accepted')
        message = _('Inventory synchronized with central.') if not failed else (
            failed[:1].error or _('Central synchronization is still pending. Retry after restoring the connection.'))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Branch Synchronization'), 'message': message,
            'type': 'warning' if failed else 'success', 'sticky': bool(failed),
            'next': {'type': 'ir.actions.client', 'tag': 'reload'}}}

    @api.model
    def _check_enrolled_store(self, store):
        if self._param('inventory_protocol') == '0':
            raise ValidationError(self._legacy_connection_message(store.code))
        codes = json.loads(self._param('stores', '[]'))
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        replica = self.env['ab_replica_db'].get_current_from_config()
        if not replica or json.loads(self._param('replica_scope', 'null')) != [replica.db_serial, replica._connection_store_codes()]:
            raise ValidationError(_('Connect this branch to central before selling.'))
        live = self._is_live_store(store)
        if live and self._param('offline_ready.' + str(store.id)) != self._offline_snapshot_scope(store):
            raise ValidationError(_('Download the central stock snapshot before selling this product.'))
        rollout = None if live else self._rollout_states().get(store.code)
        if rollout and rollout.get('ticket') and rollout['state'] == 'ready' and not self._param('ready'):
            proof = json.loads(self._param('rollout_proof.' + str(store.id), '{}'))
            if proof.get('ticket') != rollout['ticket'] or proof.get('digest') != rollout.get('verified_digest'):
                raise ValidationError(_('This branch database lacks its verified opening snapshot.'))
        if rollout and rollout['state'] != 'ready':
            raise ValidationError(self._opening_status_message({store.code: rollout}))
        if (not self._param('authorized') or (not live and not rollout and not self._param('ready'))
                or self._param('origin') != origin or store.code not in codes):
            raise ValidationError(_('Connect this branch to central before selling.'))

    @api.model
    def _check_enrollment_integrity(self, stores):
        if not stores:
            return
        domain = fields.Domain('store_id', 'in', stores.ids)
        if self.env['ab_sales_stock_allocation'].sudo().search_count(domain, limit=1):
            raise ValidationError(_('Reconcile existing local native stock movements before enabling central synchronization.'))
        sales = self.env['ab_sales_header'].sudo().with_context(active_test=False).search(
            domain & (fields.Domain('native_submitted', '=', True) | fields.Domain('native_posted', '=', True)))
        sales = sales.filtered(lambda sale: not (
            sale.status == 'cancelled' and sale.native_cancelled_by_id
            and sale.native_cancelled_at and (sale.native_cancel_reason or '').strip()))
        returns = self.env['ab_sales_return_header'].sudo().with_context(active_test=False).search(
            domain & fields.Domain('native_posted', '=', True))
        payments = self.env['ab_sales_native_payment'].sudo().search(domain)
        events = [('sale', sales), ('return', returns),
                  ('sale_settle', payments.filtered(lambda payment: not payment.return_id).sale_id),
                  ('return_settle', payments.return_id)]
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        for kind, documents in events:
            if not documents:
                continue
            operations = self.sudo().with_context(active_test=False).search(
                domain & fields.Domain('direction', '=', 'out') & fields.Domain('origin', '=', origin)
                & fields.Domain('kind', '=', kind) & fields.Domain('document_model', '=', documents._name)
                & fields.Domain('document_id', 'in', documents.ids))
            recorded = {(operation.document_id, operation.store_id.id) for operation in operations}
            if {(document.id, document.store_id.id) for document in documents} - recorded:
                raise ValidationError(_('Confirmed native transactions require reconciliation before enabling central synchronization.'))

    @api.model
    def _save_connection(self, info):
        if info.get('authentication') != 'user_api_key' or info.get('version') != 2 or info.get('origin') != self.env['ir.config_parameter'].sudo().get_param('database.uuid'):
            raise ValidationError(_('Invalid central connection response.'))
        codes = info.get('stores', [])
        if (not isinstance(codes, list) or not codes or any(not isinstance(code, str) or not code for code in codes)
                or len(set(codes)) != len(codes) or type(info.get('replica_serial')) is not int
                or info['replica_serial'] <= 0):
            raise ValidationError(_('Invalid central connection response.'))
        stores = self.env['ab_store'].sudo().search(fields.Domain('code', 'in', codes))
        if not codes or len(stores) != len(codes) or info.get('default_store') not in codes:
            raise ValidationError(_('Synchronize assigned stores before connecting.'))
        replica = self.env['ab_replica_db'].get_current_from_config()
        if replica and replica.db_serial != info['replica_serial']:
            raise ValidationError(_('Central connection details do not match this branch.'))
        if not replica or not set(stores.ids).issubset(set(replica._sync_stores().ids)):
            raise ValidationError(_('Replicate the branch identity and store assignments before connecting.'))
        protocol = info.get('inventory_protocol')
        if type(protocol) is not int or protocol not in (0, 3):
            raise ValidationError(_('Invalid central connection response.'))
        live = info.get('live_stores', [])
        if not isinstance(live, list) or any(code not in codes for code in live):
            raise ValidationError(_('Invalid central connection response.'))
        previous_codes = json.loads(self._param('stores', '[]')) if self._param('authorized') else []
        new_stores = stores.filtered(lambda store: store.code not in previous_codes)
        if protocol == 3:
            new_stores.lock_for_update(allow_referencing=True)
            rollouts = info.get('rollouts', {})
            self._check_enrollment_integrity(new_stores.filtered(
                lambda store: store.code not in live and not (rollouts.get(store.code, {}).get('ticket')
                                   and rollouts[store.code]['origin'] == info['origin'])))
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('ab_central_branch_connection.replica_scope', json.dumps([replica.db_serial, replica._connection_store_codes()]))
        params.set_param('ab_central_branch_connection.live_stores', json.dumps(live))
        states = info.get('rollouts', {})
        encoded = json.dumps(states, sort_keys=True)
        if self._param('rollouts', '{}') != encoded:
            params.set_param('ab_central_branch_connection.rollouts', encoded)
        if protocol == 0 or not self._param('authorized') or any(store.code not in live for store in new_stores):
            params.set_param('ab_central_branch_connection.ready', False)
        params.set_param('ab_central_branch_connection.stores', json.dumps(codes))
        floors = info.get('cutover_serials', {})
        if not isinstance(floors, dict) or any(code not in codes or type(n) is not int or n < 0 for code, n in floors.items()):
            raise ValidationError(_('Invalid central connection response.'))
        holds = info.get('held_products', {})
        if not isinstance(holds, dict) or any(code not in codes or not isinstance(items, list) or
                any(not isinstance(item, str) for item in items) for code, items in holds.items()):
            raise ValidationError(_('Invalid central connection response.'))
        params.set_param('ab_central_branch_connection.held_products', json.dumps(holds))
        params.set_param('ab_central_branch_connection.cutover_serials', json.dumps(floors))
        params.set_param('ab_central_branch_connection.origin', info['origin'])
        params.set_param('ab_central_branch_connection.inventory_protocol', str(protocol))
        params.set_param('ab_central_branch_connection.authorized', protocol == 3)
        if protocol == 0:
            params.set_param('ab_central_branch_connection.connection_status', 'connected_legacy')
        elif set(codes) == set(live):
            params.set_param('ab_central_branch_connection.connection_status', 'connected')
        return protocol == 3

    @api.model
    def _refresh_snapshots(self, store_ids=None, product_codes=None, skip_busy=False, only_if_changed=False):
        if not self._param('authorized'):
            return False
        stores = self.env['ab_store'].sudo().search(fields.Domain('code', 'in', json.loads(self._param('stores', '[]'))))
        if store_ids is not None:
            stores = stores.filtered(lambda store: store.id in store_ids)
        if not stores:
            return True
        # Coalesce full downloads. A cashier can still fetch the items on the bill
        # from central while a background publisher is waiting for another page.
        if product_codes is None:
            replica = self.env['ab_replica_db'].sudo().get_current_from_config()
            if not replica:
                raise ValidationError(_('Central connection details do not match this branch.'))
            if not replica.try_lock_for_update(allow_referencing=True):
                if skip_busy:
                    return False
                raise ConcurrencyError(_('Central synchronization is incomplete. The previous stock snapshot is retained.'))
        origin = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        params = self.env['ir.config_parameter'].sudo()
        with self.env.cr.savepoint():
            downloads = {}
            for store in stores:
                after, page_state = 0, None
                pages = []
                key = 'ab_branch_sync.snapshot_token.%s' % store.id
                previous = False
                live = self._is_live_store(store)
                ready = (self._param('offline_ready.' + str(store.id)) == self._offline_snapshot_scope(store)
                         if live else self._param('ready'))
                if self._rollout_states().get(store.code, {}).get('state') != 'snapshot' and only_if_changed and len(stores) == 1 and product_codes is None and ready:
                    # Read the marker in the same database snapshot as the local cache.
                    previous = params.search([('key', '=', key)], limit=1).value
                while True:
                    body = {'origin': origin, 'store': store.code, 'after': after, 'codes': product_codes}
                    if product_codes is None:
                        body.update(conditional=True, previous=previous if after == 0 else False)
                    snapshot = self._request('snapshot', body)
                    token = snapshot.get('snapshot_token')
                    if token is not None and (not isinstance(token, str) or len(token) != 64
                                              or any(c not in '0123456789abcdef' for c in token)):
                        raise ValidationError(_('Invalid central stock snapshot.'))
                    if snapshot.get('unchanged'):
                        if not previous or after or token != previous or snapshot.get('origin') != origin or snapshot.get('store') != store.code:
                            raise ValidationError(_('Invalid central stock snapshot.'))
                        return 'unchanged'
                    revision = snapshot.get('revision')
                    state = (revision, snapshot.get('watermark'), snapshot.get('accepted_serials', []), token)
                    if page_state is not None and state != page_state:
                        raise ValidationError(_('Invalid snapshot continuation.'))
                    page_state = state
                    pages.append(snapshot)
                    next_after = snapshot.get('next')
                    if next_after is None:
                        break
                    if type(next_after) is not int or next_after <= after:
                        raise ValidationError(_('Invalid snapshot continuation.'))
                    after = next_after
                downloads[store] = pages
            # Cashiers and cache writers share this lock only during publication.
            if len(stores.try_lock_for_update(allow_referencing=True)) != len(stores):
                if skip_busy:
                    return False
                raise ConcurrencyError(_('Central synchronization is incomplete. The previous stock snapshot is retained.'))
            for store, pages in downloads.items():
                snapshot = pages[-1]
                revision = snapshot['revision']
                cache = self.env['ab_sales_inventory'].sudo()
                domain = fields.Domain('store_id', '=', store.id) & fields.Domain('central_initialized', '=', True)
                rollout = self._rollout_states().get(store.code, {})
                initial = rollout.get('state') == 'snapshot' and product_codes is None
                if rollout.get('fresh_seed') and rollout['state'] == 'snapshot':
                    if not initial:
                        raise ValidationError(_('Awaiting verified branch opening stock.'))
                    proof = json.loads(self._param('rollout_proof.' + str(store.id), '{}'))
                    if proof.get('ticket') == rollout['ticket']:
                        continue
                    issue = self._fresh_store_issue(store)
                    if issue:
                        raise ValidationError(issue)
                live = self._is_live_store(store)
                scope = self._offline_snapshot_scope(store) if live else False
                first_live = live and self._param('offline_ready.' + str(store.id)) != scope
                if first_live and product_codes is not None:
                    raise ValidationError(_('Download the central stock snapshot before selling this product.'))
                if initial or first_live:
                    # Replace earlier cache generations atomically inside the publication savepoint.
                    domain = fields.Domain('store_id', '=', store.id)
                    cache.with_context(active_test=False).search(domain).write({
                        'balance':0, 'central_batches':[], 'central_initialized':False,
                        'central_revision':0, 'central_watermark':0, 'central_accepted_serials':[]})
                if snapshot.get('snapshot_token') and cache.search_count(domain & (
                        fields.Domain('central_revision', '>', revision)
                        | fields.Domain('central_watermark', '>', snapshot['watermark'])), limit=1):
                    # A restored central database must not certify a branch cache ahead of it.
                    raise ValidationError(_('Invalid snapshot continuation.'))
                seen = set()
                for page in pages:
                    cache._accept_central_snapshot(store, page)
                    seen.update(item['code'] for item in page['products'])
                if product_codes is not None:
                    domain &= fields.Domain('product_code', 'in', product_codes)
                absent = self.env['ab_sales_inventory'].sudo().search(domain).filtered(lambda row: row.product_code not in seen and row.central_revision <= revision and row.central_watermark <= snapshot['watermark'])
                absent.write({'balance': 0, 'central_batches': [], 'central_revision': revision,
                              'central_watermark': snapshot['watermark'],
                              'central_accepted_serials': snapshot.get('accepted_serials', []), 'last_sync_at': snapshot['at']})
                if initial:
                    self._rollout_proof(store, pages, rollout['ticket'])
                if first_live:
                    params.set_param('ab_central_branch_connection.offline_ready.' + str(store.id), scope)
                # A partial publication cannot certify the rest of the store.
                params.set_param('ab_branch_sync.snapshot_token.%s' % store.id,
                                 snapshot.get('snapshot_token') if product_codes is None else False)
            if (product_codes is None and store_ids is None
                    and all(not row.get('fresh_seed') or row['state'] == 'ready' for row in self._rollout_states().values())):
                self.env['ir.config_parameter'].sudo().set_param('ab_central_branch_connection.ready', True)
                self.env['ir.config_parameter'].sudo().set_param('ab_central_branch_connection.connection_status', 'connected')
        return True

    @api.model
    def _try_refresh_snapshots(self, **kwargs):
        try:
            with self.env.cr.savepoint():
                self._refresh_snapshots(skip_busy=True, **kwargs)
        except (requests.RequestException, ValueError, ValidationError):
            self.env['ir.config_parameter'].sudo().set_param('ab_central_branch_connection.connection_status', 'stock_error')

    @api.model
    def _sync_now(self):
        operations = self.sudo().search(self._post_cutover_domain() & fields.Domain('direction', '=', 'out') & fields.Domain('state', 'in', ['queued', 'uncertain', 'retryable']), order='serial,id', limit=100)
        for operation in operations.filtered(lambda op: op.payload.get('version') == 3)[:100]:
            operation._deliver(refresh_stock=False)
