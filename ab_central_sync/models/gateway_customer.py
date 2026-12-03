from odoo import models, _


class GatewayCustomer(models.Model):
    _inherit = 'ab_customer'

    def _central_gateway_write(self, values):
        result = self.with_context(eplus_replication=True).write(values)
        self.with_context(eplus_replication=False)._validate_fields(values)
        self.message_post(body=_('Updated through the branch API.'))
        return result
