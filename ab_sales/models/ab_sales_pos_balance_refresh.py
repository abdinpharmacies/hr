from odoo import models, _
from odoo.exceptions import AccessError, UserError


class AbSalesPosBalanceRefresh(models.TransientModel):
    _inherit = "ab_sales_pos_api"

    def _get_store_record(self, store_id):
        if not store_id:
            raise UserError(_("Store is required."))
        store = self.env["ab_store"].browse(int(store_id)).exists()
        if not store:
            raise UserError(_("Invalid store."))
        store.check_access("read")
        self.env['ab_sales_header'].check_access('read')
        if not store.active or not store.allow_sale:
            raise UserError(_("Invalid store."))
        if not (self.env.su or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('ab_sales.group_ab_sales_manager')):
            allowed = self.env['ab_sales_header']._get_allowed_store_ids()
            user = self.env.user.sudo()
            departments = user.env['ab_hr_department']
            if 'ab_department_ids' in user._fields:
                departments |= user.ab_department_ids
            if 'ab_employee_ids' in user._fields:
                departments |= user.ab_employee_ids.department_id
            assigned = departments.store_id
            if (allowed and store.id not in allowed) or (assigned and store not in assigned):
                raise AccessError(_("The selected store is not in the replica Allowed Sales Stores."))
        return store
