from odoo import fields, models, _, api
from odoo.exceptions import AccessError


class CustomerInherit(models.Model):
    _name = 'ab_customer'
    _inherit = ['ab_costcenter_second_auth', 'ab_customer', ]

    eplus_serial = fields.Integer(index=True, readonly=True)

    last_update_date = fields.Datetime(index=True, readonly=True)

    eplus_create_date = fields.Datetime()

    # _sql_constraints = [
    #     ('ab_product_eplus_serial_unique', 'unique(eplus_serial)', 'ePlus Serial CAN NOT BE DUPLICATED!')]

    # def write(self, values):
    #     res = super().write(values)
    #
    #     if self.env.context.get('eplus_replication'):
    #         return res
    #     cc_user = self._get_cc_user(values)
    #
    #     if not cc_user:
    #         raise AccessError(_("Wrong Password"))
    #
    #     for rec in self:
    #         msg = _("Edited by %s") % cc_user.name
    #         rec.message_post(body=msg)
    #     return res
