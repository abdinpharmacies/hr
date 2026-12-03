from lxml import etree
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class BranchModelCapture(models.AbstractModel):
    _inherit = 'base'

    def _gateway_capture_values(self, names):
        self.ensure_one()
        values = self.read(names, load=None)[0]
        values.pop('id', None)
        for name in names:
            if self._fields[name].type == 'many2one' and values.get(name):
                related = self[name]
                key = 'code' if 'code' in related._fields else 'name'
                values[name] = {key: related[key]}
        return values

    def _gateway_policy(self):
        if self._name.startswith(('ab_sales_', 'ab_purchase_', 'ab_inventory', 'ab_stock_', 'ab_transfer_')) or self._name in ('ab_accounting_je_header', 'ab_accounting_je_line', 'ab_product_source'):
            return None
        if self._name.startswith(('ir.', 'res.', 'ab_branch_gateway', 'ab_branch_sync')):
            return None
        if self.env.su and (self.env.context.get('branch_gateway_apply') or self.env.context.get('replication')):
            return None
        params = self.env['ir.config_parameter'].sudo()
        if params.get_param('server_gateway') != 'True' or params.get_param('ab_branch_gateway.capture') != 'True' or 'ab_branch_gateway_request' not in self.env.registry:
            return None
        policy = self.env['ab_branch_gateway_request']._policies().get(self._name)
        return policy

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        result = super().get_view(view_id, view_type, **options)
        policy = self._gateway_policy()
        if view_type == 'form' and policy:
            result = dict(result)
            arch = etree.fromstring(result['arch'])
            if policy['permission'] != 'write':
                arch.set('create', '0')
                arch.set('edit', '0')
            for node in arch.xpath('.//field'):
                if node.get('name') not in policy['writable_fields']:
                    node.set('readonly', '1')
            if not arch.get('js_class'):
                arch.set('js_class', 'ab_central_master_form')
            result['arch'] = etree.tostring(arch, encoding='unicode')
        return result

    @api.model_create_multi
    def create(self, vals_list):
        if self._gateway_policy():
            raise UserError(_('Submit this master record to Central before creating its local copy.'))
        return super().create(vals_list)

    def write(self, vals):
        policy = self._gateway_policy()
        if not policy:
            return super().write(vals)
        for record in self:
            record.check_access('write')
            self.env['ab_branch_gateway_request']._submit_master(self._name, vals, local_id=record.id)
        return True
