from odoo import api, models
from odoo.http import request


class GatewayCentralAPIKey(models.Model):
    _inherit = 'res.users.apikeys'

    def _check_credentials(self, *, scope, key):
        user_id = super()._check_credentials(scope=scope, key=key)
        if user_id and scope == 'rpc' and request:
            user = self.env['res.users'].sudo().browse(user_id)
            synchronization_user = user.has_group('ab_central_sync.group_inventory_writer') or self.env[
                'ab_central_sync_binding'].sudo().with_context(active_test=False).search_count(
                    [('user_id', '=', user_id)], limit=1)
            if synchronization_user:
                path = request.httprequest.path.rstrip('/')
                if (path != '/json/2/ab_central_sync_gateway/execute'
                        and not path.startswith(('/ab_central_sync/v3/', '/ab_central_sync/v4/'))):
                    return None
        return user_id


class GatewayInventoryCredential(models.Model):
    _inherit = 'ab_replica_db'

    @api.model
    def _inventory_connection(self, user, serial, origin, *args, **kwargs):
        replica, stores, info = super()._inventory_connection(user, serial, origin, *args, **kwargs)
        installation = self.env['ab_central_sync_binding']._for_branch(user, replica, origin)
        stores &= installation._stores()
        default = replica.default_sales_store_id & stores or stores[:1]
        codes = stores.mapped('code')
        info = dict(info, stores=codes, default_store=default.code,
                    held_products={code: value for code, value in info.get('held_products', {}).items() if code in codes},
                    cutover_serials={code: value for code, value in info.get('cutover_serials', {}).items() if code in codes})
        return replica, stores, info
