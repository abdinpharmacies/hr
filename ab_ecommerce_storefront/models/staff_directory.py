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
        groups="base.group_system",
    )

    ab_storefront_staff_operations = fields.Char(
        string="Allowed Operations", compute="_compute_storefront_staff_operations", groups="base.group_system",
    )

    ab_storefront_staff_operation_ids = fields.Many2many(
        "res.groups", string="Allowed Operations",
        compute="_compute_storefront_staff_operation_ids",
        inverse="_inverse_storefront_staff_operation_ids",
        domain=lambda self: fields.Domain(
            "id", "in", self.env["ab_ecommerce_staff_user_wizard"]._operation_groups().ids,
        ),
        groups="base.group_system",
    )

    @api.depends("all_group_ids")
    def _compute_storefront_staff_operation_ids(self):
        operations = self.env["ab_ecommerce_staff_user_wizard"]._operation_groups()
        administrator = self.env.ref("base.group_system")
        for user in self:
            user.ab_storefront_staff_operation_ids = (
                operations if administrator in user.all_group_ids else user.all_group_ids & operations
            )

    def _inverse_storefront_staff_operation_ids(self):
        operations = self.env["ab_ecommerce_staff_user_wizard"]._operation_groups()
        staff = self.env.ref("ab_ecommerce_storefront.group_staff_operations")
        for user in self:
            user._check_storefront_staff_admin()
            selected = user.ab_storefront_staff_operation_ids
            groups = (user.group_ids - operations) | selected | staff
            user.sudo().write({"group_ids": [fields.Command.set(groups.ids)]})

    def write(self, values):
        if "ab_storefront_staff_operation_ids" in values:
            for user in self:
                user._check_storefront_staff_admin()
            self.env["ab_ecommerce_staff_user_wizard"]._validate_operation_commands(
                values["ab_storefront_staff_operation_ids"],
            )
        return super().write(values)

    @api.depends("all_group_ids")
    @api.depends_context("lang")
    def _compute_storefront_staff_operations(self):
        operations = self.env["ab_ecommerce_staff_user_wizard"]._operation_groups()
        for user in self:
            user.ab_storefront_staff_operations = ", ".join((user.all_group_ids & operations).mapped("name"))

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

    @api.model
    def action_storefront_homepage(self):
        user = self.env.user
        if user.has_group("base.group_system") or user.has_group("ab_ecommerce_storefront.group_staff_website_tools"):
            return self.env.ref("website.website_preview").sudo().read()[0]
        if not user.has_group("ab_ecommerce_storefront.group_staff_homepage"):
            raise AccessError(self.env._("You are not allowed to perform this storefront operation."))
        return {"type": "ir.actions.client", "tag": "ab_storefront_homepage_preview"}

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
            "context": dict(self.env.context, is_action_res_users=True),
        }

    def action_storefront_change_staff_password(self):
        self._check_storefront_staff_admin()
        action = self.action_change_password_wizard()
        action["context"] = {
            "active_model": "res.users",
            "active_id": self.id,
            "active_ids": self.ids,
        }
        return action

    def action_storefront_send_staff_password_link(self):
        self._check_storefront_staff_admin()
        return self.with_context(create_user=not bool(self.login_date)).action_reset_password()
