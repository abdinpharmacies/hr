from odoo import _, models
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.ab_odoo_connect.json2 import PREFIX, decrypt_secret, encrypt_secret


class SystemParameterEncryption(models.Model):
    _inherit = 'ir.config_parameter'

    def action_encrypt_parameter_values(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Only system administrators can encrypt parameter values.'))
        self.check_access('write')
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset(['key', 'value'])
        if not self or any(not record.value for record in self):
            raise ValidationError(_('Select parameters with nonempty values.'))
        updates = []
        for record in self:
            if record.value.startswith(PREFIX):
                decrypt_secret(record.value)
            else:
                updates.append((record, encrypt_secret(record.value)))
        for record, encrypted in updates:
            record.write({'value': encrypted})
        return {'type': 'ir.actions.client', 'tag': 'reload'}
