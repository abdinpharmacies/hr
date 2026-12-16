from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class StaffDirectory(models.Model):
    _inherit = "res.users"

    ab_storefront_staff_access_role = fields.Selection(
        [
            ("employee", "Employee"),
            ("website_editor", "Website Editor"),
            ("website_designer", "Website Editor and Designer"),
            ("administrator", "Administrator"),
        ],
        string="Access Rights",
        compute="_compute_storefront_staff_access_role",
        groups="website.group_website_designer",
    )

    @api.depends("all_group_ids")
    def _compute_storefront_staff_access_role(self):
        administrator = self.env.ref("base.group_system")
        designer = self.env.ref("website.group_website_designer")
        editor = self.env.ref("website.group_website_restricted_editor")
        for user in self:
            groups = user.all_group_ids
            user.ab_storefront_staff_access_role = (
                "administrator" if administrator in groups else
                "website_designer" if designer in groups else
                "website_editor" if editor in groups else "employee"
            )

    def _check_storefront_staff_admin(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can manage staff users here."))
        self.check_access("write")
        if self.share or not set(self.company_ids.ids).issubset(set(self.env.user.company_ids.ids)):
            raise AccessError(_("This account cannot be managed from this screen."))

    def action_storefront_edit_staff_user(self):
        self._check_storefront_staff_admin()
        return {
            "type": "ir.actions.act_window",
            "name": _("Edit Staff User"),
            "res_model": "res.users",
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref("base.view_users_form").id,
            "target": "current",
        }

    def action_storefront_send_staff_password_link(self):
        self._check_storefront_staff_admin()
        return self.with_context(create_user=not bool(self.login_date)).action_reset_password()
