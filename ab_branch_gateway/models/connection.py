from odoo import api, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_odoo_connect.json2 import encrypt_secret

CONNECTION_KEYS = frozenset({'server_gateway'})
SECRET_KEYS = frozenset({'ab_central_branch_connection.api_key'})


class GatewayConnectionParameters(models.Model):
    _inherit = 'ir.config_parameter'

    def action_encrypt_api_keys(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can manage connections.'))
        self.check_access('write')
        if not self:
            raise ValidationError(_('Select at least one API key parameter.'))
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset(['key', 'value'])
        if set(self.mapped('key')) - SECRET_KEYS:
            raise ValidationError(_('Select only connection API key parameters.'))
        if any(not record.value for record in self):
            raise ValidationError(_('Selected API key parameters must have a value.'))
        prepared = [(record, encrypt_secret(record.value)) for record in self]
        for record, encrypted in prepared:
            if record.value != encrypted:
                record.write({'value': encrypted})
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('API Key Encryption'),
                'message': _('Selected API keys are encrypted.'),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }

    def _gateway_secret_values(self, values):
        values = dict(values)
        if values.get('key') in SECRET_KEYS and values.get('value'):
            values['value'] = encrypt_secret(values['value'])
        return values

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create([self._gateway_secret_values(values) for values in vals_list])
        if CONNECTION_KEYS.intersection(records.mapped('key')) and hasattr(self, '_invalidate_branch_sync_connection'):
            self._invalidate_branch_sync_connection()
        return records

    def write(self, vals):
        changed = bool(CONNECTION_KEYS.intersection(self.mapped('key') + [vals.get('key')]))
        previous = {key: self.sudo().get_param(key) for key in CONNECTION_KEYS} if changed else {}
        if 'value' in vals and 'key' not in vals:
            keys = set(self.mapped('key'))
            if keys and keys <= SECRET_KEYS:
                vals = self._gateway_secret_values(dict(vals, key=next(iter(keys))))
                vals.pop('key', None)
            elif keys & SECRET_KEYS:
                secrets = self.filtered(lambda record: record.key in SECRET_KEYS)
                secrets.write(vals)
                (self - secrets).write(vals)
                return True
        else:
            vals = self._gateway_secret_values(vals)
        result = super().write(vals)
        if changed and previous != {key: self.sudo().get_param(key) for key in CONNECTION_KEYS} and hasattr(self, '_invalidate_branch_sync_connection'):
            self._invalidate_branch_sync_connection()
        return result

    def unlink(self):
        changed = bool(CONNECTION_KEYS.intersection(self.mapped('key')))
        result = super().unlink()
        if changed and hasattr(self, '_invalidate_branch_sync_connection'):
            self._invalidate_branch_sync_connection()
        return result
