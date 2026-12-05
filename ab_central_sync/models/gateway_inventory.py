from odoo import models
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
                        and path not in {
                            '/ab_sales_cashier/v1/handover/wallets',
                            '/ab_sales_cashier/v1/handover/prepare',
                            '/ab_sales_cashier/v1/handover/confirm',
                            '/ab_sales_cashier/v1/handover/status',
                        }
                        and not path.startswith(('/ab_central_sync/v3/', '/ab_central_sync/v4/'))):
                    return None
        return user_id
