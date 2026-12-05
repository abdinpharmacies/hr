import hashlib
import json
import math
from contextvars import ContextVar
from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .gateway_policy import SCALARS
GATEWAY_MODEL = ContextVar('central_gateway_model', default=None)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False, default=str).encode()).hexdigest()


class GatewayOperation(models.Model):
    _name = 'ab_central_sync_request'
    _description = 'Unified API Request'
    _rec_name = 'request_id'
    _order = 'id desc'

    binding_id = fields.Many2one('ab_central_sync_binding', string='Branch', required=True, ondelete='restrict', readonly=True)
    request_id = fields.Char(required=True, readonly=True, index=True)
    source_reference = fields.Char(required=True, readonly=True)
    model_name = fields.Char(required=True, readonly=True)
    payload_hash = fields.Char(required=True, readonly=True)
    state = fields.Selection([('queued', 'Queued'), ('rejected', 'Rejected'), ('pending_replication', 'Pending Replication'), ('completed', 'Completed')], default='queued', readonly=True)
    record_id = fields.Integer(readonly=True)
    snapshot = fields.Json(readonly=True)
    acknowledged_revision = fields.Char(readonly=True)
    error_code = fields.Char(readonly=True)
    _identity_unique = models.Constraint('UNIQUE(binding_id, request_id)', 'Request identity already exists.')
    _event_unique = models.Constraint('UNIQUE(binding_id, model_name, source_reference)', 'Business event already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_('The synchronization service maintains the journal.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su or set(vals) & {'binding_id', 'request_id', 'source_reference', 'model_name', 'payload_hash'}:
            raise AccessError(_('Operation payloads and identities are immutable.'))
        return super().write(vals)

    def unlink(self):
        raise AccessError(_('Archive synchronization operations instead of deleting them.'))

    @api.model
    def _policy(self, name):
        policy = self.env['ab_central_sync_policy'].sudo().search(fields.Domain('model_name', '=', name), limit=1)
        if not policy:
            raise AccessError(_('Model API access is unavailable.'))
        return policy

    def _records(self, policy, binding, ids=None):
        model = self.env[policy.model_name].sudo().with_context(active_test=False, allowed_company_ids=binding._stores().mapped('company_id').ids)
        domain = policy._domain(binding)
        if ids is not None:
            if not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids):
                raise ValidationError(_('Invalid target reference.'))
            domain &= fields.Domain('id', 'in', ids)
        return model.search(domain, order='id', limit=201)

    @api.model
    def _read(self, binding, body):
        policy = self._policy(body.get('model'))
        limit, after = body.get('limit', 100), body.get('after', 0)
        if type(limit) is not int or not 1 <= limit <= 200 or type(after) is not int or after < 0:
            raise ValidationError(_('Invalid page cursor.'))
        domain = policy._domain(binding) & fields.Domain('id', '>', after)
        filters = body.get('filters', [])
        if not isinstance(filters, list) or len(filters) > 20:
            raise ValidationError(_('Invalid search filters.'))
        for item in filters:
            if (not isinstance(item, list) or len(item) != 3 or item[0] not in policy._allowed_names()
                    or item[1] not in ('=', '!=', 'in', '>', '>=', '<', '<=', 'ilike')):
                raise AccessError(_('Search field access is unavailable.'))
            domain &= fields.Domain(*item)
        records = self.env[policy.model_name].sudo().with_context(active_test=False, allowed_company_ids=binding._stores().mapped('company_id').ids).search(domain, order='id', limit=limit + 1)
        page = records[:limit]
        return {'version': 4, 'state': 'completed', 'records': policy._projection(page, body.get('fields'), binding),
                'after': page[-1].id if len(records) > limit else False}

    def _response(self, binding, policy, requested=None):
        self.ensure_one()
        if self.binding_id != binding:
            raise AccessError(_('Branch API access is unavailable.'))
        result = {'version': 4, 'request_id': self.request_id, 'state': self.state, 'error_code': self.error_code or False}
        if self.record_id:
            records = self._records(policy, binding, [self.record_id])
            if not records:
                raise AccessError(_('Target record access is unavailable.'))
            result['result'] = policy._projection(records, requested, binding)[0]
        if self.state == 'pending_replication':
            result['replication_revision'] = self._replication(policy)['revision']
        return result

    def _replication(self, policy):
        self.ensure_one()
        allowed = set(policy._allowed_names()) | {'id'}
        if set(self.snapshot or {}) - allowed:
            raise AccessError(_('Required replication fields are no longer readable.'))
        values = dict(self.snapshot or {})
        revision = fingerprint({'request_id': self.request_id, 'model': self.model_name, 'values': values})
        return {'model': self.model_name, 'values': values, 'revision': revision}

    @api.model
    def _submit(self, binding, body, retry=False):
        required = {'version', 'request_id', 'origin', 'model', 'operation', 'source_reference', 'values'}
        optional = {'target_reference', 'dependencies', 'fields', 'post', 'target_code', 'lines'}
        if not required <= body.keys() or body.keys() - required - optional or body['version'] != 4:
            raise ValidationError(_('Invalid request content.'))
        request_id = str(UUID(body['request_id']))
        policy = self._policy(body['model'])
        if policy.permission != 'write' or body['operation'] not in ('create', 'write'):
            raise AccessError(_('This model is read only.'))
        immutable = {k: v for k, v in body.items() if k != 'fields'}
        digest = fingerprint(immutable)
        binding.lock_for_update(allow_referencing=True)
        existing = self.sudo().search(fields.Domain('binding_id', '=', binding.id) & fields.Domain('request_id', '=', request_id), limit=1)
        if existing:
            if existing.payload_hash != digest:
                return {'version': 4, 'request_id': request_id, 'state': 'rejected', 'error_code': 'identity_conflict'}
            if existing.state != 'rejected' or not retry:
                return existing._response(binding, policy, body.get('fields'))
        source = body['source_reference']
        if not isinstance(source, str) or not source or len(source) > 200:
            raise ValidationError(_('Invalid business event reference.'))
        prior = self.sudo().search(fields.Domain('binding_id', '=', binding.id) & fields.Domain('model_name', '=', policy.model_name) & fields.Domain('source_reference', '=', source), limit=1)
        if prior and prior != existing:
            return {'version': 4, 'request_id': request_id, 'state': 'rejected', 'error_code': 'identity_conflict'}
        dependencies = body.get('dependencies', [])
        if not isinstance(dependencies, list) or len(dependencies) > 100 or any(not isinstance(x, str) for x in dependencies):
            raise ValidationError(_('Invalid dependencies.'))
        accepted = self.sudo().search(fields.Domain('binding_id', '=', binding.id) & fields.Domain('request_id', 'in', dependencies) & fields.Domain('state', '=', 'completed'))
        if len(set(dependencies)) != len(accepted):
            return {'version': 4, 'request_id': request_id, 'state': 'dependency_pending', 'error_code': 'dependency_pending'}
        values = body['values']
        if not isinstance(values, dict) or not values or set(values) - set(policy._allowed_names(write=True)):
            raise AccessError(_('Write field access is unavailable.'))
        model = self.env[policy.model_name].with_user(binding.user_id).sudo().with_context(
            allowed_company_ids=binding._stores().mapped('company_id').ids, lang='en_US')
        if any(model._fields[n].type not in SCALARS | {'many2one'} for n in values):
            raise ValidationError(_('Unsupported field type.'))
        values = self._resolve_references(policy, binding, values)
        for name, value in values.items():
            field = model._fields[name]
            if field.type == 'many2one' and value and (type(value) is not int or not policy._relation_allowed(field.comodel_name, value, binding)):
                raise AccessError(_('Related record access is unavailable.'))
        if policy.model_name in ('ab_inventory', 'ab_product', 'ab_product_source', 'ab_sales_header', 'ab_sales_line'):
            raise AccessError(_('Use the approved inventory workflow.'))
        if policy.model_name == 'ab_accounting_je_header' and (body.get('post') is not True or not isinstance(body.get('lines'), list) or not body['lines']):
            raise ValidationError(_('Accounting requests require journal lines and posting.'))
        if body.get('lines') and policy.model_name != 'ab_accounting_je_header':
            raise ValidationError(_('Journal lines are unavailable for this model.'))
        if policy.scope == 'store' and '.' not in policy.store_path:
            if body['operation'] == 'create':
                stores = binding._stores()
                if len(stores) != 1:
                    raise ValidationError(_('A single branch store is required for creation.'))
                values = dict(values, **{policy.store_path: stores.id})
        operation = existing or self.sudo().create({'binding_id': binding.id, 'request_id': request_id, 'source_reference': source,
            'model_name': policy.model_name, 'payload_hash': digest})
        operation.write({'state': 'queued', 'error_code': False})
        try:
            with self.env.cr.savepoint():
                guard = GATEWAY_MODEL.set(policy.model_name)
                try:
                    if body['operation'] == 'create':
                        record = model.create(values)
                    else:
                        target = body.get('target_reference')
                        if not target and body.get('target_code') and 'code' in model._fields and 'code' in policy._allowed_names():
                            matches = model.search(policy._domain(binding) & fields.Domain('code', '=', body['target_code']), limit=2)
                            if len(matches) == 1:
                                target = matches.id
                        record = self._records(policy, binding, [target])
                        if len(record) != 1:
                            raise AccessError(_('Target record access is unavailable.'))
                        actor = record.with_user(binding.user_id).sudo()
                        if policy.model_name == 'ab_customer':
                            actor.with_context(eplus_replication=True).write(values)
                            actor.with_context(eplus_replication=False)._validate_fields(values)
                            actor.message_post(body=_('Updated through the branch API.'))
                        else:
                            actor.write(values)
                finally:
                    GATEWAY_MODEL.reset(guard)
                if body['operation'] == 'create' and policy.scope == 'explicit':
                    self.env['ab_central_sync_record_scope'].sudo().create({'policy_id': policy.id, 'record_id': record.id})
                if not self._records(policy, binding, [record.id]):
                    raise AccessError(_('Target record access is unavailable.'))
                if body.get('lines'):
                    self._create_journal_lines(binding, record, body['lines'])
                if body.get('post'):
                    if policy.model_name != 'ab_accounting_je_header':
                        raise AccessError(_('Posting is unavailable for this model.'))
                    record.with_user(binding.user_id).sudo().btn_post_je()
                operation.write({'record_id': record.id, 'snapshot': policy._projection(record, binding=binding)[0],
                                 'state': 'pending_replication' if policy.need_replication else 'completed'})
        except (AccessError, UserError, ValidationError):
            operation.write({'state': 'rejected', 'error_code': 'business_rejected'})
        return operation._response(binding, policy, body.get('fields'))

    @api.model
    def _execute(self, binding, action, body):
        if not isinstance(body, dict) or body.get('origin') != binding.origin:
            raise AccessError(_('Branch API access is unavailable.'))
        if action == 'connection':
            policies = self.env['ab_central_sync_policy'].sudo().search(fields.Domain([]))
            return {'version': 4, 'state': 'completed', 'policies': [{'model': p.model_name, 'permission': p.permission,
                    'readable_fields': p._allowed_names(), 'writable_fields': p._allowed_names(write=True),
                    'need_replication': p.need_replication} for p in policies]}
        if action == 'rpc':
            return self._rpc(binding, body)
        if action == 'read':
            return self._read(binding, body)
        if action in ('submit', 'retry'):
            return self._submit(binding, body, retry=action == 'retry')
        if action not in ('status', 'replication', 'acknowledge'):
            raise AccessError(_('Operation API access is unavailable.'))
        request_id = str(UUID(body['request_id']))
        operation = self.sudo().search(fields.Domain('binding_id', '=', binding.id) & fields.Domain('request_id', '=', request_id), limit=1)
        if not operation:
            return {'version': 4, 'request_id': request_id, 'state': 'not_found'}
        policy = self._policy(operation.model_name)
        result = operation._response(binding, policy, body.get('fields'))
        if operation.state == 'pending_replication':
            batch = operation._replication(policy)
            if action == 'replication':
                result['replication'] = batch
            elif action == 'acknowledge':
                if body.get('revision') != batch['revision']:
                    raise ValidationError(_('Replication revision does not match.'))
                operation.write({'acknowledged_revision': batch['revision'], 'state': 'completed'})
                result['state'] = 'completed'
        return result

    @api.model
    def _rpc(self, binding, body):
        policy = self._policy(body.get('model'))
        if not policy.need_replication:
            raise AccessError(_('Replication is disabled for this model.'))
        model = self.env[policy.model_name].sudo().with_context(active_test=False, allowed_company_ids=binding._stores().mapped('company_id').ids)
        method = body.get('method')
        args, kwargs = body.get('args', []), body.get('kwargs', {})
        if not isinstance(args, list) or not isinstance(kwargs, dict):
            raise ValidationError(_('Invalid request content.'))
        allowed = set(policy._allowed_names()) | {'id'}
        if method == 'fields_get':
            metadata = model.fields_get(list(allowed), attributes=['type', 'string', 'relation'])
            return {'result': metadata}
        if method not in ('search_read', 'search_count', 'read') or set(kwargs) - {'fields', 'limit', 'offset', 'order'}:
            raise AccessError(_('Operation API access is unavailable.'))
        domain = policy._domain(binding)
        if method == 'read':
            ids = args[0] if args else []
            if not isinstance(ids, list) or any(type(i) is not int for i in ids):
                raise ValidationError(_('Invalid target reference.'))
            domain &= fields.Domain('id', 'in', ids)
        else:
            supplied = args[0] if args else []
            if not isinstance(supplied, list) or len(supplied) > 100:
                raise ValidationError(_('Invalid search filters.'))
            for leaf in supplied:
                if leaf in ('&', '|', '!'):
                    continue
                if not isinstance(leaf, (list, tuple)) or len(leaf) != 3 or leaf[0] not in allowed or leaf[1] not in ('=', '!=', 'in', 'not in', '>', '>=', '<', '<=', 'ilike'):
                    raise AccessError(_('Search field access is unavailable.'))
            domain &= fields.Domain(supplied)
        if method == 'search_count':
            return {'result': model.search_count(domain)}
        order = kwargs.get('order', 'id')
        if not isinstance(order, str) or any(part.strip().split()[0] not in allowed for part in order.split(',') if part.strip()):
            raise AccessError(_('Search field access is unavailable.'))
        limit, offset = kwargs.get('limit', 200), kwargs.get('offset', 0)
        if type(limit) is not int or not 1 <= limit <= 10000 or type(offset) is not int or offset < 0:
            raise ValidationError(_('Invalid page cursor.'))
        records = model.search(domain, limit=limit, offset=offset, order=order)
        requested = kwargs.get('fields')
        if method == 'read' and len(args) > 1:
            requested = args[1]
        return {'result': policy._projection(records, requested, binding)}

    def _create_journal_lines(self, binding, header, lines):
        policy = self._policy('ab_accounting_je_line')
        if policy.permission != 'write' or not 1 <= len(lines) <= 500:
            raise AccessError(_('Journal line access is unavailable.'))
        model = self.env[policy.model_name].with_user(binding.user_id).sudo()
        prepared = []
        allowed = set(policy._allowed_names(write=True)) - {'header_id', 'store_id'}
        for line in lines:
            if not isinstance(line, dict) or not line or set(line) - allowed:
                raise AccessError(_('Write field access is unavailable.'))
            line = self._resolve_references(policy, binding, line)
            for name, value in line.items():
                field = model._fields[name]
                if field.type not in SCALARS | {'many2one'}:
                    raise ValidationError(_('Unsupported field type.'))
                if field.type == 'many2one' and value and (type(value) is not int or not policy._relation_allowed(field.comodel_name, value, binding)):
                    raise AccessError(_('Related record access is unavailable.'))
            prepared.append(dict(line, header_id=header.id, store_id=header.store_id.id))
        if any(not math.isfinite(sum(float(row.get(name) or 0) for row in prepared)) for name in ('debit_val', 'credit_val')):
            raise ValidationError(_('Invalid request content.'))
        model.create(prepared)

    def _resolve_references(self, policy, binding, values):
        values = dict(values)
        model = self.env[policy.model_name]
        for name, value in values.items():
            field = model._fields[name]
            if field.type in ('float', 'monetary') and value is not None:
                try:
                    valid = type(value) in (int, float) and math.isfinite(value)
                except OverflowError:
                    valid = False
                if not valid:
                    raise ValidationError(_('Invalid request content.'))
            if field.type == 'integer' and value is not None and (type(value) is not int or not -(2 ** 31) <= value < 2 ** 31):
                raise ValidationError(_('Invalid request content.'))
            if field.type == 'boolean' and type(value) is not bool:
                raise ValidationError(_('Invalid request content.'))
            if field.type in ('char', 'text', 'html') and value is not None and value is not False and not isinstance(value, str):
                raise ValidationError(_('Invalid request content.'))
            if field.type != 'many2one' or not isinstance(value, dict):
                continue
            if len(value) != 1 or next(iter(value)) not in ('code', 'name'):
                raise ValidationError(_('Invalid related record reference.'))
            key = next(iter(value))
            related_policy = self._policy(field.comodel_name)
            if key not in related_policy._allowed_names():
                raise AccessError(_('Related record access is unavailable.'))
            matches = self.env[field.comodel_name].sudo().search(related_policy._domain(binding) & fields.Domain(key, '=', value[key]), limit=2)
            if len(matches) != 1:
                raise AccessError(_('Related record access is unavailable.'))
            values[name] = matches.id
        return values
