from contextvars import ContextVar
from odoo import models

GATEWAY_MODEL = ContextVar('central_gateway_model', default=None)


class GatewayReplicationGuard(models.AbstractModel):
    _inherit = 'base'

    def _get_active_replication_override_policy(self):
        if self.env.su and GATEWAY_MODEL.get() == self._name:
            return None
        return super()._get_active_replication_override_policy()
