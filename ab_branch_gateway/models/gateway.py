import json
import hashlib
import logging
from datetime import timedelta
from uuid import UUID, uuid4
from urllib.parse import urlsplit

import requests
from odoo import api, fields, models, _, SUPERUSER_ID
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.ab_odoo_connect.json2 import Json2Client, decrypt_secret, connection_parameters


_logger = logging.getLogger(__name__)


class BranchGatewayRequest(models.Model):
    _name = 'ab_branch_gateway_request'
    _description = 'Branch Model Request'
    _order = 'id desc'
    _rec_name = 'request_id'

    request_id = fields.Char(required=True, readonly=True, index=True)
    model_name = fields.Char(required=True, readonly=True)
    central_first = fields.Boolean(readonly=True)
    local_id = fields.Integer(readonly=True)
    payload = fields.Json(required=True, readonly=True)
    destination = fields.Char(required=True, readonly=True, default=lambda self: self._destination())
    state = fields.Selection([('queued', 'Queued'), ('uncertain', 'Uncertain'), ('rejected', 'Rejected'), ('pending_replication', 'Pending Replication'), ('completed', 'Completed')], default='queued', readonly=True)
    central_id = fields.Integer(readonly=True)
    result = fields.Json(readonly=True)
    attempts = fields.Integer(readonly=True)
    next_retry = fields.Datetime(readonly=True)
    error_code = fields.Char(readonly=True)
    _request_unique = models.Constraint('UNIQUE(request_id)', 'Request identity already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_('The synchronization service maintains the journal.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su or set(vals) & {'central_first', 'request_id', 'model_name', 'local_id', 'payload', 'destination'}:
            raise AccessError(_('Operation payloads and identities are immutable.'))
        return super().write(vals)

    def unlink(self):
        raise AccessError(_('Archive synchronization operations instead of deleting them.'))

    @api.model
    def _destination(self):
        shared = connection_parameters(self.env)
        target = [shared['url'], shared['database']]
        return hashlib.sha256(json.dumps(target).encode()).hexdigest()

    @api.model
    def _client(self):
        shared = connection_parameters(self.env)
        url = shared['url']
        parsed = urlsplit(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValidationError(_('Configure a valid Central URL.'))
        key = decrypt_secret(shared['key'])
        database = shared['database']
        if not key or not database:
            raise ValidationError(_('Configure the Central database and API key.'))
        return Json2Client(url, database, key, shared['origin'])

    @api.model
    def _policies(self):
        raw = self.env['ir.config_parameter'].sudo().get_param('ab_branch_gateway.policies', '[]')
        return {p['model']: p for p in json.loads(raw)}

    @api.model
    def _enqueue(self, model, operation, values, local_id=0, target_reference=None, dependencies=None, target_code=None, lines=None, post=False, central_first=False, request_id=None):
        policy = self._policies().get(model)
        if not policy or policy['permission'] != 'write' or operation not in ('create', 'write'):
            raise AccessError(_('This model is read only.'))
        if not isinstance(values, dict) or set(values) - set(policy['writable_fields']):
            raise AccessError(_('Write field access is unavailable.'))
        params = self.env['ir.config_parameter'].sudo()
        request_id = str(uuid4()) if request_id is None else str(UUID(request_id))
        payload = {'version': 4, 'origin': params.get_param('database.uuid'), 'request_id': request_id,
            'model': model, 'operation': operation, 'source_reference': request_id, 'values': values,
            'dependencies': dependencies or []}
        if lines is not None:
            payload['lines'] = lines
            payload['post'] = post
        if target_reference:
            payload['target_reference'] = target_reference
        if target_code:
            payload['target_code'] = target_code
        previous = self.sudo().search(fields.Domain('request_id', '=', request_id), limit=1)
        if previous:
            if previous.create_uid != self.env.user or (operation == 'write' and previous.local_id != local_id) or previous.central_first != central_first or previous.payload != payload or previous.destination != self._destination():
                raise AccessError(_('Operation payloads and identities are immutable.'))
            return previous
        record = self.sudo().create({'central_first': central_first, 'request_id': request_id, 'model_name': model, 'local_id': local_id, 'payload': payload})
        registry, record_id = self.env.registry, record.id
        def deliver():
            try:
                with registry.cursor() as cr:
                    service = api.Environment(cr, SUPERUSER_ID, {})
                    service[self._name].browse(record_id)._deliver()
                    cr.commit()
                with registry.cursor() as cr:
                    service = api.Environment(cr, SUPERUSER_ID, {})
                    service[self._name].browse(record_id)._acknowledge()
                    cr.commit()
            except Exception:
                _logger.warning('Branch gateway delivery deferred for request %s', record_id)
        self.env.cr.postcommit.add(deliver)
        return record

    def _apply(self, batch):
        self.ensure_one()
        if batch.get('model') != self.model_name or not isinstance(batch.get('values'), dict):
            raise ValidationError(_('Invalid replication response.'))
        values = batch['values']
        expected = hashlib.sha256(json.dumps({'request_id': self.request_id, 'model': self.model_name, 'values': values}, sort_keys=True, separators=(',', ':'), allow_nan=False, default=str).encode()).hexdigest()
        if batch.get('revision') != expected:
            raise ValidationError(_('Invalid replication response.'))
        central_id = values.get('id')
        if type(central_id) is not int or central_id != self.central_id:
            raise ValidationError(_('Invalid replication response.'))
        cache = self.env['ab_branch_gateway_snapshot'].sudo()
        snapshot = cache.search(fields.Domain([('request_id', '=', self.id)]), limit=1)
        data = {'values': values, 'revision': batch['revision'], 'local_id': self.local_id, 'destination': self.destination}
        if snapshot:
            snapshot.write(data)
        else:
            snapshot = cache.create(dict(data, model_name=self.model_name, central_id=central_id, request_id=self.id))
        if self.central_first:
            snapshot._apply_to_local()
            super(BranchGatewayRequest, self.sudo()).write({'local_id': snapshot.local_id})
            return snapshot
        if self.local_id and self.model_name in self.env.registry and self.model_name not in ('ab_accounting_je_header', 'ab_accounting_je_line', 'ab_inventory', 'ab_product_source', 'ab_sales_header', 'ab_sales_line'):
            record = self.env[self.model_name].sudo().browse(self.local_id).exists()
            pending = self.sudo().search(fields.Domain([('model_name', '=', self.model_name), ('local_id', '=', self.local_id), ('id', '>', self.id), ('state', '!=', 'completed')]))
            protected = {name for item in pending for name in item.payload.get('values', {})}
            writable = {k: v for k, v in values.items() if k not in protected and k in record._fields and k not in ('id', 'create_date', 'write_date') and record._fields[k].type != 'many2one' and not record._fields[k].compute and not record._fields[k].related}
            if record and writable:
                record.with_context(branch_gateway_apply=True, replication=True, eplus_replication=True).write(writable)
        return snapshot

    def _deliver(self, force_retry=False):
        self.ensure_one()
        if self.state == 'completed' or (self.state == 'rejected' and not force_retry):
            return
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset()
        if self.state == 'completed' or (self.state == 'rejected' and not force_retry):
            return
        if self.destination != self._destination():
            self.sudo().write({'state': 'rejected', 'error_code': 'destination_changed'})
            return
        client = self._client()
        if self.payload.get('origin') != client.origin:
            raise ValidationError(_('The request belongs to another installation.'))
        try:
            response = client.request('status', {'request_id': self.request_id})
            if response.get('state') == 'not_found':
                response = client.request('submit', self.payload)
            if force_retry and response.get('state') == 'rejected':
                response = client.request('retry', self.payload)
            state = response.get('state')
            if state not in ('completed', 'pending_replication', 'rejected', 'dependency_pending'):
                raise ValidationError(_('Invalid operation status.'))
            result = response.get('result', {})
            self.sudo().write({'state': 'queued' if state == 'dependency_pending' else state,
                'central_id': result.get('id') or self.central_id, 'result': result,
                'error_code': response.get('error_code')})
            if state == 'pending_replication':
                response = client.request('replication', {'request_id': self.request_id})
                batch = response.get('replication')
                if not batch:
                    raise ValidationError(_('Invalid replication response.'))
                try:
                    with self.env.cr.savepoint():
                        snapshot = self._apply(batch)
                except (UserError, ValueError):
                    self.sudo().write({'error_code': 'replication_incomplete', 'next_retry': fields.Datetime.now() + timedelta(minutes=5)})
                    return
                self.sudo().write({'next_retry': fields.Datetime.now(), 'error_code': False})
                return snapshot
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            self.sudo().write({'state': 'rejected' if status in (400, 401, 403) else 'uncertain', 'error_code': 'authorization_or_validation_failed' if status in (400, 401, 403) else 'connection_failed'})
        except (requests.RequestException, ValueError):
            self.sudo().write({'state': 'uncertain', 'error_code': 'connection_failed'})
        self.sudo().write({'attempts': self.attempts + 1, 'next_retry': fields.Datetime.now() + timedelta(seconds=min(3600, 30 * 2 ** min(self.attempts, 7)))})

    def _acknowledge(self):
        self.ensure_one()
        snapshot = self.env['ab_branch_gateway_snapshot'].sudo().search(fields.Domain([('request_id', '=', self.id)]), limit=1)
        if not snapshot or self.state != 'pending_replication':
            return
        client = self._client()
        if self.destination != self._destination() or self.payload.get('origin') != client.origin:
            self.sudo().write({'state': 'rejected', 'error_code': 'destination_changed'})
            return
        response = client.request('acknowledge', {'request_id': self.request_id, 'revision': snapshot.revision})
        if response.get('state') == 'completed':
            self.sudo().write({'state': 'completed', 'error_code': False})

    @api.model
    def _cron_deliver(self):
        domain = fields.Domain('state', 'in', ['queued', 'uncertain', 'pending_replication']) & (fields.Domain('next_retry', '=', False) | fields.Domain('next_retry', '<=', fields.Datetime.now()))
        connection_failed = False
        for record in self.sudo().search(domain, order='id', limit=50):
            try:
                with self.env.cr.savepoint():
                    record._deliver()
                if record.state == 'uncertain':
                    connection_failed = True
                    break
            except (UserError, ValueError, OSError):
                record.write({'error_code': 'delivery_failed', 'next_retry': fields.Datetime.now() + timedelta(minutes=5)})
        if connection_failed:
            return
        for record in self.sudo().search(fields.Domain('state', '=', 'pending_replication'), limit=50):
            registry, record_id = self.env.registry, record.id
            def acknowledge(registry=registry, record_id=record_id):
                try:
                    with registry.cursor() as cr:
                        env = api.Environment(cr, self.env.uid, {})
                        env[self._name].browse(record_id)._acknowledge()
                        cr.commit()
                except (requests.RequestException, UserError, ValueError):
                    return
            self.env.cr.postcommit.add(acknowledge)

    def action_retry(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can retry synchronization.'))
        self.check_access('read')
        self.sudo().filtered(lambda r: r.state != 'completed').write({'next_retry': False, 'state': 'queued'})
        for record in self.sudo():
            record._deliver(force_retry=True)
        self._cron_deliver()


class BranchGatewaySnapshot(models.Model):
    _name = 'ab_branch_gateway_snapshot'
    _description = 'Stored Central Model Snapshot'
    request_id = fields.Many2one('ab_branch_gateway_request', ondelete='restrict')
    model_name = fields.Char(required=True, index=True)
    central_id = fields.Integer(required=True, index=True)
    local_id = fields.Integer()
    destination = fields.Char(required=True, default=lambda self: self.env['ab_branch_gateway_request']._destination())
    source_key = fields.Char(string='Snapshot Identity', compute='_compute_source_key', store=True, precompute=True)
    values = fields.Json(required=True)
    revision = fields.Char(required=True)
    _record_unique = models.Constraint('UNIQUE(request_id)', 'Central snapshot already exists.')
    _source_unique = models.Constraint('UNIQUE(source_key)', 'Central snapshot already exists.')

    @api.depends('destination', 'request_id', 'model_name', 'central_id')
    def _compute_source_key(self):
        for record in self:
            identity = 'request:%s' % record.request_id.id if record.request_id else '%s:%s' % (record.model_name, record.central_id)
            record.source_key = '%s:%s' % (record.destination, identity)


    def _apply_to_local(self):
        self.ensure_one()
        if self.model_name not in self.env.registry:
            return
        if not self.request_id.central_first and self.model_name not in ('ab_doctor', 'ab_customer', 'ab_product', 'ab_contract', 'ab_promo_program', 'ab_costcenter', 'ab_hr_employee'):
            return
        model = self.env[self.model_name].sudo().with_context(active_test=False, replication=True, branch_gateway_apply=True, eplus_replication=True)
        record = model.browse(self.local_id).exists() if self.local_id else model.browse()
        if not record:
            mapped = self.env['ab_branch_gateway_request'].sudo().search(fields.Domain([('model_name', '=', self.model_name), ('central_id', '=', self.central_id), ('destination', '=', self.destination), ('local_id', '>', 0)]), order='id desc', limit=1)
            record = model.browse(mapped.local_id).exists() if mapped else model.browse()
        for key in ('code', 'accid'):
            if not record and self.values.get(key) and key in model._fields:
                candidates = model.search(fields.Domain(key, '=', self.values[key]), limit=2)
                if len(candidates) == 1:
                    record = candidates
        values = {k: v for k, v in self.values.items() if k in model._fields and k not in ('id', 'create_date', 'write_date') and model._fields[k].type != 'many2one' and not model._fields[k].compute and not model._fields[k].related}
        if self.request_id.central_first:
            for name, value in self.values.items():
                field = model._fields.get(name)
                if field and field.type == 'many2one' and value and not field.compute and not field.related:
                    mapped = self.sudo().search(fields.Domain([('destination', '=', self.destination), ('model_name', '=', field.comodel_name), ('central_id', '=', value), ('local_id', '>', 0)]), limit=1)
                    if not mapped:
                        raise ValidationError(_('Replicate related records before applying this record.'))
                    values[name] = mapped.local_id
            if self.model_name == 'ab_customer' and not values.get('default_store_id'):
                stores = self.env['ab_replica_db'].get_current_from_config()._sync_stores()
                if len(stores) != 1:
                    raise ValidationError(_('A single branch store is required for creation.'))
                values['default_store_id'] = stores.id
        if record:
            pending = self.env['ab_branch_gateway_request'].sudo().search(fields.Domain([('model_name', '=', self.model_name), ('local_id', '=', record.id), ('state', '!=', 'completed'), ('id', '!=', self.request_id.id)]))
            protected = {k for item in pending if item.state != 'rejected' or not item.central_first for k in item.payload.get('values', {})}
            record.write({k: v for k, v in values.items() if k not in protected})
        elif self.model_name in ('ab_doctor', 'ab_customer') or self.request_id.central_first:
            if self.request_id.central_first:
                missing = [name for name, field in model._fields.items()
                           if field.required and field.store and not field.compute and not field.related
                           and name not in {'id', 'create_uid', 'write_uid', 'create_date', 'write_date'}
                           and name not in values]
                if missing:
                    raise ValidationError(_('Replicate all required fields before creating the Branch copy.'))
            record = model.create(values)
        if record:
            self.local_id = record.id



class BranchGatewayRetry(models.Model):
    _inherit = 'ab_branch_sync_operation'

    @api.model
    def _param(self, key, default=False):
        value = super()._param(key, default)
        if key == 'api_key' and isinstance(value, str) and value.startswith('fernet:'):
            return decrypt_secret(value)
        return value
