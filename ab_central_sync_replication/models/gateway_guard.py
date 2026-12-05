from odoo import models

from odoo.addons.ab_central_sync.models.gateway import GATEWAY_MODEL


class GatewayReplicationGuard(models.AbstractModel):
    _inherit = 'base'

    def _get_active_replication_override_policy(self):
        if self.env.su and GATEWAY_MODEL.get() == self._name:
            return None
        return super()._get_active_replication_override_policy()
