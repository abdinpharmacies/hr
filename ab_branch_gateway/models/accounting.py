from odoo import fields, models, _
from odoo.exceptions import UserError


class BranchGatewayJournal(models.Model):
    _inherit = 'ab_accounting_je_header'

    def write(self, values):
        if values.get('is_posted') and self.env['ab_branch_gateway_request'].sudo().search_count(fields.Domain([('model_name', '=', self._name), ('local_id', 'in', self.ids)]), limit=1):
            raise UserError(_('This journal must be posted through Central.'))
        return super().write(values)

    def _gateway_values(self, records, names):
        result = []
        for record in records:
            values = record.read(names, load=None)[0]
            values.pop('id', None)
            for name in names:
                field = record._fields[name]
                if field.type == 'many2one' and values.get(name):
                    related = record[name]
                    key = 'code' if 'code' in related._fields else 'name'
                    values[name] = {key: related[key]}
            result.append(values)
        return result

    def action_send_to_central(self):
        self.ensure_one()
        self.check_access('write')
        self.line_ids.check_access('read')
        if self.is_posted or self.is_frozen:
            raise UserError(_('Send an unposted journal to Central.'))
        gateway = self.env['ab_branch_gateway_request']
        previous = gateway.sudo().search(fields.Domain([('model_name', '=', self._name), ('local_id', '=', self.id)]), order='id desc', limit=1)
        if not previous:
            policies = gateway._policies()
            header_policy = policies.get(self._name, {})
            line_policy = policies.get('ab_accounting_je_line', {})
            if header_policy.get('permission') != 'write' or line_policy.get('permission') != 'write':
                raise UserError(_('Accounting API access is read only.'))
            field_names = [n for n in header_policy['writable_fields'] if n != 'store_id']
            line_fields = [n for n in line_policy['writable_fields'] if n not in ('header_id', 'store_id')]
            values = self._gateway_values(self, field_names)[0]
            lines = self._gateway_values(self.line_ids, line_fields)
            previous = gateway._enqueue(self._name, 'create', values, local_id=self.id, lines=lines, post=True)
        return {'type': 'ir.actions.act_window', 'res_model': 'ab_branch_gateway_request', 'res_id': previous.id, 'view_mode': 'form', 'target': 'current'}
