from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError
from odoo.tools import config
from odoo.addons.queue_job.exception import RetryableJobError

from ..allocation import digest
from ..remote_protocol import READ_ACTIONS, WRITE_ACTIONS, identity, positive, validate, validate_request, validate_result
from ..remote_transport import call, RemoteUnavailable, RemoteRejected
from .stocktaking import check_engine, engine


class RemoteOperation(models.Model):
    _name = 'ab_stocktaking_remote_operation'
    _description = 'Remote Stocktaking Operation'
    _order = 'id desc'

    name = fields.Char(required=True, readonly=True, index=True)
    direction = fields.Selection([('out', 'Outgoing'), ('in', 'Incoming')], required=True, readonly=True)
    source_uuid = fields.Char(required=True, readonly=True, index=True)
    source_serial = fields.Integer(required=True, readonly=True)
    target_serial = fields.Integer(required=True, readonly=True)
    store_id = fields.Many2one('ab_store', required=True, readonly=True, ondelete='restrict', index=True)
    actor_id = fields.Many2one('res.users', required=True, readonly=True, ondelete='restrict', index=True)
    origin_actor = fields.Integer(required=True, readonly=True)
    origin_actor_name = fields.Char(required=True, readonly=True)
    action = fields.Char(required=True, readonly=True)
    fingerprint = fields.Char(required=True, readonly=True)
    envelope = fields.Json(required=True, readonly=True, groups='base.group_system,ab_inventory_stocktaking.group_stocktaking_remote_service')
    result = fields.Json(readonly=True, groups='base.group_system,ab_inventory_stocktaking.group_stocktaking_remote_service')
    state = fields.Selection([('queued', 'Queued'), ('done', 'Done'), ('rejected', 'Rejected'),
                              ('attention', 'Needs Attention')], default='queued', required=True, readonly=True, index=True)
    error = fields.Text(readonly=True)
    attempts = fields.Integer(readonly=True)
    finished_at = fields.Datetime(readonly=True)
    acknowledged_at = fields.Datetime(readonly=True)
    document_id = fields.Many2one('ab_stocktaking_document', readonly=True, ondelete='restrict')

    _remote_identity = models.Constraint('UNIQUE(direction, source_uuid, name)', 'Remote stocktaking request already exists.')

    @api.model_create_multi
    def create(self, values):
        check_engine(self)
        return super().create(values)

    def write(self, values):
        check_engine(self)
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Stocktaking history cannot be deleted.'))

    @api.model
    def _operator(self, store_id):
        if self.env.su or not (self.env.is_system() or self.env.user.has_group(
                'ab_inventory_stocktaking.group_stocktaking_poster')):
            raise AccessError(_('Stocktaking access is required.'))
        return self.env['ab_stocktaking_session']._store(store_id)

    @api.model
    def _central(self):
        client = self.env['ab_sales_inventory']._sales_stock_client()
        if not client:
            raise ValidationError(_('Configure the enrolled Central connection over HTTPS.'))
        return client

    @api.model
    def _route(self, store_id):
        client = self._central()
        try:
            route = call(client.url, client.database, client.key, 'ab_stocktaking_document/remote_route',
                         dict(serial=client.replica_serial, origin=client.origin, store=store_id))
            if (not isinstance(route, dict) or set(route) != {'target_serial', 'route', 'company', 'store_code'}
                    or type(route['target_serial']) is not int or route['target_serial'] <= 0
                    or not isinstance(route['route'], str) or len(route['route']) != 64):
                raise RemoteRejected()
            selected = self.env['ab_store'].browse(store_id)
            if (route['company'] != selected.sudo().company_id.id or route['store_code'] != selected.code):
                raise RemoteRejected()
            positive(route['company'])
            return route
        except RemoteUnavailable:
            raise ValidationError(_('The remote stocktaking connection is unavailable.')) from None
        except (RemoteRejected, ValueError):
            raise ValidationError(_('Configure a unique authorized destination for this store.')) from None

    @api.model
    def _request(self, store_id, action, payload, request_identity, route):
        inventory = self.env['ab_sales_inventory']
        return dict(schema='stocktaking-remote-1', identity=request_identity,
                    source_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                    source_serial=self._central().replica_serial,
                    source_origin=inventory._sales_transport_origin(), actor=self.env.uid,
                    actor_name=self.env.user.name, store=store_id, action=action, payload=payload,
                    gateway=inventory._offline_destination(),
                    lang=self.env.user.lang or 'en_US', **route)

    @api.model
    @api.readonly
    def read_remote(self, store_id, action, payload):
        self._operator(store_id)
        try:
            validate(action, payload)
            if action not in READ_ACTIONS:
                raise ValueError('Invalid read')
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking request.')) from None
        request = self._request(store_id, action, payload, str(uuid4()), self._route(store_id))
        return self._send(request)['result']

    @api.model
    def prepare(self, store_id, action, payload, request_identity):
        self._operator(store_id)
        try:
            identity(request_identity)
            validate(action, payload)
            if action not in WRITE_ACTIONS:
                raise ValueError('Invalid write')
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking request.')) from None
        self.env.user.lock_for_update()
        source_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        records = engine(self)
        existing = records.search(fields.Domain('direction', '=', 'out')
                                  & fields.Domain('source_uuid', '=', source_uuid)
                                  & fields.Domain('name', '=', request_identity), limit=1)
        if existing:
            request = existing.envelope
            if (existing.actor_id.id != self.env.uid or existing.store_id.id != store_id
                    or request['action'] != action or request['payload'] != payload):
                raise ValidationError(_('The original remote request was changed.'))
            return existing.id
        pending = records.search(fields.Domain('direction', '=', 'out')
                                 & fields.Domain('actor_id', '=', self.env.uid)
                                 & fields.Domain('store_id', '=', store_id)
                                 & (fields.Domain('state', 'in', ['queued', 'attention'])
                                    | (fields.Domain('state', '=', 'done')
                                       & fields.Domain('acknowledged_at', '=', False))), limit=1)
        if pending:
            raise ValidationError(_('Resolve the pending remote request before changing this store.'))
        request = self._request(store_id, action, payload, request_identity, self._route(store_id))
        with self.env.cr.savepoint():
            record = records.create(dict(name=request_identity, direction='out', source_uuid=source_uuid,
                source_serial=request['source_serial'], target_serial=request['target_serial'], store_id=store_id,
                actor_id=self.env.uid, origin_actor=self.env.uid, origin_actor_name=self.env.user.name,
                action=action, fingerprint=validate_request(request), envelope=request))
            record.with_delay(identity_key='stocktaking-remote/' + request_identity, max_retries=20)._deliver_remote()
            return record.id

    def _owned(self):
        self.ensure_one()
        self.check_access('read')
        if self.env.su or self.direction != 'out' or (self.actor_id != self.env.user and not self.env.is_system()):
            raise AccessError(_('Stocktaking access is required.'))
        self._operator(self.store_id.id)
        return engine(self)

    def status(self):
        record = self._owned()
        return dict(id=record.id, identity=record.name, state=record.state, error=record.error or '',
                    result=record.result if record.state == 'done' else False)

    @api.model
    @api.readonly
    def pending(self, store_id):
        self._operator(store_id)
        record = engine(self).search(fields.Domain('direction', '=', 'out')
            & fields.Domain('actor_id', '=', self.env.uid) & fields.Domain('store_id', '=', store_id)
            & (fields.Domain('state', 'in', ['queued', 'attention'])
               | (fields.Domain('state', '=', 'done') & fields.Domain('acknowledged_at', '=', False))), limit=1)
        return dict(identity=record.name, action=record.action, payload=record.envelope['payload']) if record else False

    def acknowledge(self):
        record = self._owned()
        record.lock_for_update()
        record.invalidate_recordset()
        if record.state not in ('done', 'rejected'):
            raise ValidationError(_('Resolve the pending remote request before changing this store.'))
        if not record.acknowledged_at:
            record.write(dict(acknowledged_at=fields.Datetime.now()))
        return True

    def dispatch(self):
        record = self._owned()
        record._dispatch()
        return self.status()

    @api.model
    def _send(self, request):
        client = self._central()
        try:
            answer = call(client.url, client.database, client.key, 'ab_stocktaking_document/remote_forward',
                          dict(serial=client.replica_serial, origin=client.origin, request=request))
        except RemoteUnavailable:
            raise ValidationError(_('The remote stocktaking connection is unavailable.')) from None
        except (RemoteRejected, ValueError):
            raise ValidationError(_('The remote stocktaking request was rejected.')) from None
        if (not isinstance(answer, dict) or answer.get('identity') != request['identity']
                or answer.get('fingerprint') != digest(request)
                or answer.get('state') not in ('done', 'pending', 'rejected')):
            raise ValidationError(_('The remote stocktaking acknowledgment is invalid.'))
        if answer['state'] != 'done':
            raise ValidationError(_('The remote stocktaking connection is unavailable.') if answer['state'] == 'pending'
                                  else _('The remote stocktaking request was rejected.'))
        try:
            validate_result(request['action'], answer.get('result'))
        except (TypeError, ValueError):
            raise ValidationError(_('The remote stocktaking acknowledgment is invalid.')) from None
        return answer

    def _dispatch(self):
        self.ensure_one()
        check_engine(self)
        self.lock_for_update()
        self.invalidate_recordset()
        if self.state not in ('queued', 'attention'):
            return
        request = self.envelope
        actor = self.actor_id
        if not actor.active or actor.share or not (actor.has_group('base.group_system') or actor.has_group(
                'ab_inventory_stocktaking.group_stocktaking_poster')):
            self.write(dict(state='attention', error=_('The remote requester no longer has stocktaking access.')))
            return
        normal = self.with_user(actor)
        if (request['gateway'] != normal.env['ab_sales_inventory']._offline_destination()
                or request['source_uuid'] != normal.env['ir.config_parameter'].sudo().get_param('database.uuid')):
            self.write(dict(state='attention', error=_('The remote destination changed; verify the original request.')))
            return
        try:
            route = normal._route(self.store_id.id)
        except ValidationError:
            self.write(dict(state='queued', error=_('The remote stocktaking connection is unavailable.')))
            return
        if route != {key: request[key] for key in ('target_serial', 'route', 'company', 'store_code')}:
            self.write(dict(state='attention', error=_('The remote destination changed; verify the original request.')))
            return
        self.write(dict(attempts=self.attempts + 1, state='queued'))
        client = normal._central()
        try:
            answer = call(client.url, client.database, client.key, 'ab_stocktaking_document/remote_forward',
                          dict(serial=client.replica_serial, origin=client.origin, request=request))
        except RemoteUnavailable:
            self.write(dict(error=_('The remote stocktaking connection is unavailable.')))
            return
        except (RemoteRejected, ValueError):
            self.write(dict(state='attention', error=_('The remote stocktaking request needs review.')))
            return
        if (not isinstance(answer, dict) or answer.get('identity') != self.name
                or answer.get('fingerprint') != self.fingerprint
                or answer.get('state') not in ('done', 'pending', 'rejected')):
            self.write(dict(state='attention', error=_('The remote stocktaking acknowledgment is invalid.')))
        elif answer['state'] == 'done':
            try:
                validate_result(self.action, answer.get('result'))
            except (TypeError, ValueError):
                self.write(dict(state='attention', error=_('The remote stocktaking acknowledgment is invalid.')))
            else:
                self.write(dict(state='done', result=answer['result'], error=False, finished_at=fields.Datetime.now()))
        elif answer['state'] == 'rejected':
            self.write(dict(state='rejected', error=_('The remote stocktaking request was rejected.'),
                            finished_at=fields.Datetime.now()))
        else:
            self.write(dict(error=_('The remote stocktaking connection is unavailable.')))

    def _deliver_remote(self):
        self.ensure_one()
        if not self.env.su:
            raise AccessError(_('Use the stocktaking workflow.'))
        record = engine(self)
        record._dispatch()
        if record.state == 'queued':
            job_uuid = self.env.context.get('job_uuid')
            job = self.env['queue.job'].sudo().search(fields.Domain('uuid', '=', job_uuid), limit=1) if job_uuid else False
            if job and job.max_retries and job.retry + 1 >= job.max_retries:
                record.write(dict(state='attention', error=_('The remote stocktaking request needs review.')))
            else:
                raise RetryableJobError(_('The remote stocktaking connection is unavailable.'))

    @api.model
    def configure_receiver(self, user_id, gateway_uuid):
        if not self.env.is_system():
            raise AccessError(_('Only Settings administrators can configure remote stocktaking.'))
        try:
            positive(user_id)
            identity(gateway_uuid)
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking configuration.')) from None
        user = self.env['res.users'].browse(user_id).exists()
        if not user or not user.active or user.share or user._is_superuser() or not user.has_group(
                'ab_inventory_stocktaking.group_stocktaking_remote_service'):
            raise ValidationError(_('Select an authorized remote stocktaking service user.'))
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('ab_inventory_stocktaking.remote_gateway_user', user_id)
        params.set_param('ab_inventory_stocktaking.remote_gateway_uuid', gateway_uuid)
        return True

    @api.model
    def execute(self, request, gateway_uuid, target_uuid):
        params = self.env['ir.config_parameter'].sudo()
        if (self.env.su or not self.env.user.has_group('ab_inventory_stocktaking.group_stocktaking_remote_service')
                or str(self.env.uid) != params.get_param('ab_inventory_stocktaking.remote_gateway_user')
                or gateway_uuid != params.get_param('ab_inventory_stocktaking.remote_gateway_uuid')):
            raise AccessError(_('Remote stocktaking service access is required.'))
        try:
            fingerprint = validate_request(request)
            if (request['target_serial'] != int(config.get('db_serial', 0) or 0)
                    or target_uuid != params.get_param('database.uuid')):
                raise ValueError('Wrong target')
        except (TypeError, ValueError):
            raise ValidationError(_('Invalid remote stocktaking request.')) from None
        store = self.env['ab_stocktaking_session']._store(request['store'], posting=True)
        if store.sudo().company_id.id != request['company'] or store.code != request['store_code']:
            raise ValidationError(_('The remote store identity does not match.'))
        if request['action'] in WRITE_ACTIONS:
            store._sales_ledger_lock()
        language = request['lang'] if self.env['res.lang']._lang_get(request['lang']) else 'en_US'
        performer = self.with_context(lang=language)
        records = engine(self)
        existing = records.search(fields.Domain('direction', '=', 'in')
                                  & fields.Domain('source_uuid', '=', request['source_uuid'])
                                  & fields.Domain('name', '=', request['identity']), limit=1)
        if existing:
            if existing.fingerprint != fingerprint or existing.state not in ('done', 'rejected'):
                raise ValidationError(_('The original remote request was changed.'))
            return dict(identity=request['identity'], fingerprint=fingerprint, state=existing.state, result=existing.result if existing.state == 'done' else False)
        if request['action'] in READ_ACTIONS:
            result = performer._perform(request['store'], request['action'], request['payload'])
        else:
            try:
                with self.env.cr.savepoint():
                    record = records.create(dict(name=request['identity'], direction='in', source_uuid=request['source_uuid'],
                        source_serial=request['source_serial'], target_serial=request['target_serial'], store_id=store.id,
                        actor_id=self.env.uid, origin_actor=request['actor'], origin_actor_name=request['actor_name'],
                        action=request['action'], fingerprint=fingerprint, envelope=request))
                    result = performer._perform(store.id, request['action'], request['payload'])
                    record.write(dict(state='done', result=result, attempts=1, finished_at=fields.Datetime.now(),
                                      document_id=(request['payload'].get('document_id')
                                          or (result['value']['id'] if request['action'] == 'new_document' else False))))
            except UserError as error:
                record = records.create(dict(name=request['identity'], direction='in', source_uuid=request['source_uuid'],
                    source_serial=request['source_serial'], target_serial=request['target_serial'], store_id=store.id,
                    actor_id=self.env.uid, origin_actor=request['actor'], origin_actor_name=request['actor_name'],
                    action=request['action'], fingerprint=fingerprint, envelope=request, state='rejected',
                    error=str(error), finished_at=fields.Datetime.now()))
                return dict(identity=request['identity'], fingerprint=fingerprint, state='rejected', result=False)
        return dict(identity=request['identity'], fingerprint=fingerprint, state='done', result=result)

    @api.model
    def _perform(self, store_id, action, payload):
        sessions = self.env['ab_stocktaking_session']
        session = sessions.browse()
        if action == 'browser_snapshot':
            result = sessions.browser_snapshot(store_id)
        elif action == 'commit_browser':
            result = sessions._apply_browser(store_id, payload)
        elif action == 'workspace':
            result = sessions.workspace(store_id, payload['session_id'])
            session = sessions.browse(result['session_id'])
        elif action == 'start_session':
            result = sessions.start_session(store_id)
            session = sessions.browse(result)
        elif action == 'new_document':
            session = sessions.browse(payload['session_id']).exists()
            session.check_access('read')
            if len(session) != 1 or session.store_id.id != store_id:
                raise AccessError(_('Select an authorized store.'))
            result = session.new_document(payload['correction_id'])
        else:
            document = self.env['ab_stocktaking_document'].browse(payload['document_id']).exists()
            document.check_access('read')
            if len(document) != 1 or document.store_id.id != store_id:
                raise AccessError(_('Select an authorized store.'))
            session = document.session_id
            if action in WRITE_ACTIONS and document._payload(include_prices=False)['revision'] != payload['revision']:
                raise ValidationError(_('The remote document changed; refresh before continuing.'))
            if action == 'save_all_to_store' and session._remote_revision() != payload['session_revision']:
                raise ValidationError(_('The remote session changed; refresh before continuing.'))
            if action == 'catalog':
                result = document.catalog(payload['query'], payload['offset'], payload['limit'])
            elif action == 'save_draft':
                result = document.save_draft(payload['counts'])
            elif action == 'add_group':
                result = document.add_group(payload['product_id'], payload['group_key'])
            elif action == 'recount_group':
                result = document.recount_group(payload['line_id'])
            else:
                result = getattr(document, action)()
        return dict(value=result, session_id=session.id if session else False,
                    session_revision=session._remote_revision() if session else False)
