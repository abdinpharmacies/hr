import hashlib
import json
from odoo import api, fields, models
from odoo.addons.ab_odoo_connect import OdooConnectionSingleton


class GatewayModelReplication(models.AbstractModel):
    _inherit = 'ab_odoo_replication'

    @api.model
    def _replicate_model(self, model_name, limit, commit, extra_fields, replicate_all, extra_domain, *args, **kwargs):
        connection = OdooConnectionSingleton(self.env)
        if not connection.is_gateway:
            return super()._replicate_model(model_name, limit, commit, extra_fields, replicate_all, extra_domain, *args, **kwargs)
        policies = {p['model']: p for p in connection.get_policies()}
        policy = policies.get(model_name)
        if not policy or not policy['need_replication']:
            return
        after = 0
        destination = self.env['ab_branch_gateway_request']._destination()
        cache = self.env['ab_branch_gateway_snapshot'].sudo()
        while True:
            response = connection.client.request('read', {'model': model_name, 'after': after,
                'limit': min(limit, 200), 'fields': policy['readable_fields']})
            for row in response['records']:
                revision = hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
                snapshot = cache.search(fields.Domain([('request_id', '=', False), ('destination', '=', destination), ('model_name', '=', model_name), ('central_id', '=', row['id'])]), limit=1)
                values = {'values': row, 'revision': revision, 'destination': destination}
                if snapshot:
                    snapshot.write(values)
                else:
                    snapshot = cache.create(dict(values, model_name=model_name, central_id=row['id']))
                snapshot._apply_to_local()
            if commit:
                self.env.cr.commit()
            if not response['after']:
                break
            after = response['after']
