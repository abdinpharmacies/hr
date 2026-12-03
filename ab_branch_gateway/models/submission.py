import json
import requests

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class CentralMasterSubmission(models.Model):
    _inherit = 'ab_branch_gateway_request'

    @api.model
    def master_options(self, model):
        if not self.env.user.has_group('base.group_user') or model not in self.env.registry:
            raise AccessError(_('This model is read only.'))
        policy = self.env[model]._gateway_policy()
        return {'enabled': bool(policy), 'writable_fields': policy['writable_fields'] if policy else []}

    def _master_values(self, model, values):
        policy = self._policies().get(model, {})
        if not isinstance(values, dict) or not values or set(values) - set(policy.get('writable_fields', [])):
            raise AccessError(_('Write field access is unavailable.'))
        result = dict(values)
        for name, value in result.items():
            field = self.env[model]._fields[name]
            if field.type == 'many2one' and value:
                if type(value) is not int:
                    raise AccessError(_('Write field access is unavailable.'))
                related = self.env[field.comodel_name].browse(value).exists()
                related.check_access('read')
                if len(related) != 1:
                    raise AccessError(_('Write field access is unavailable.'))
                key = 'code' if 'code' in related._fields else 'name'
                result[name] = {key: related[key]}
        return result

    def _submit_master(self, model, values, local_id=0, request_id=None):
        if not self.env.user.has_group('base.group_user') or model not in self.env.registry or not self.env[model]._gateway_policy():
            raise AccessError(_('This model is read only.'))
        prepared = self._master_values(model, values)
        previous = self.sudo().search(fields.Domain('request_id', '=', request_id), limit=1) if request_id else self.browse()
        if previous:
            if (previous.create_uid != self.env.user or previous.model_name != model
                    or not previous.central_first or previous.destination != self._destination()
                    or previous.payload.get('values') != prepared
                    or previous.payload.get('operation') != ('write' if local_id else 'create')
                    or (local_id and previous.local_id != local_id)):
                raise AccessError(_('Operation payloads and identities are immutable.'))
            return previous
        record = self.env[model].browse(local_id).exists() if local_id else self.env[model].browse()
        if local_id and not record:
            raise AccessError(_('Write field access is unavailable.'))
        prior = self.sudo().search(fields.Domain([('model_name', '=', model), ('local_id', '=', local_id), ('destination', '=', self._destination())]), order='id desc', limit=1) if record else self.browse()
        mapped = self.env['ab_branch_gateway_snapshot'].sudo().search(fields.Domain([('model_name', '=', model), ('local_id', '=', local_id), ('destination', '=', self._destination())]), limit=1) if record else self.env['ab_branch_gateway_snapshot']
        central_id = prior.central_id or mapped.central_id
        return self._enqueue(model, 'write' if record else 'create', prepared, local_id=local_id,
            target_reference=central_id or None, target_code=record.code if record and 'code' in record._fields and not central_id else None,
            dependencies=[prior.request_id] if prior and prior.state not in ('completed', 'rejected') else [], central_first=True, request_id=request_id)

    @api.model
    def submit_master(self, model, values, local_id=0, request_id=None):
        if model not in self.env.registry:
            raise AccessError(_('This model is read only.'))
        record = self.env[model].browse(local_id) if local_id else self.env[model]
        record.check_access('write' if local_id else 'create')
        request = self._submit_master(model, values, local_id=local_id, request_id=request_id)
        return {'request_id': request.request_id, 'state': request.state}

    @api.model
    def master_status(self, request_id):
        record = self.sudo().search(fields.Domain('request_id', '=', request_id), limit=1)
        if not record or (record.create_uid != self.env.user and not self.env.user.has_group('base.group_system')):
            raise AccessError(_('Write field access is unavailable.'))
        return {'request_id': record.request_id, 'state': record.state, 'local_id': record.local_id if record.central_first else 0,
                'replicated': bool(self.env['ab_branch_gateway_snapshot'].sudo().search_count([('request_id', '=', record.id), ('local_id', '>', 0)], limit=1)), 'model': record.model_name, 'central_id': record.central_id, 'error_code': record.error_code}

    def action_connect_model(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can manage connections.'))
        params = self.env['ir.config_parameter'].sudo()
        try:
            info = self._client().request('connection', {})
            params.set_param('ab_branch_gateway.policies', json.dumps(info['policies']))
            params.set_param('ab_branch_gateway.connection_status', 'connected')
            message = _('Model policies refreshed.')
        except (requests.RequestException, UserError, ValueError, KeyError):
            params.set_param('ab_branch_gateway.connection_status', 'unavailable')
            message = _('Model API unavailable. Inventory connection is unchanged.')
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {'message': message, 'sticky': True}}

    def run_model_cycle(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can manage connections.'))
        if self.env['ir.config_parameter'].sudo().get_param('server_gateway') != 'True':
            return False
        self._cron_deliver()
        self.env.cr.commit()
        return self.env['ab_odoo_replication'].run_replication_schema()
