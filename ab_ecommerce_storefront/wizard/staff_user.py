from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class StaffUserWizard(models.TransientModel):
    _name = "ab_ecommerce_staff_user_wizard"
    _description = "Create Website Staff User"

    name = fields.Char(required=True)
    login = fields.Char(required=True)
    email = fields.Char(required=True)
    account_id = fields.Many2one("ab_ecommerce_staff_account", readonly=True)
    active = fields.Boolean(default=True)
    new_password = fields.Char(string="Password", copy=False)
    confirm_password = fields.Char(string="Confirm Password", copy=False)
    login_from_anywhere = fields.Boolean(string="Login From Anywhere", readonly=True, default=True)
    user_id = fields.Many2one("res.users", readonly=True)
    operation_ids = fields.Many2many(
        "res.groups", string="Allowed Operations",
        domain=lambda self: fields.Domain("id", "in", self._operation_groups().ids),
    )

    @api.model
    def _operation_groups(self):
        return self.env["res.groups"].browse([
            self.env.ref("ab_ecommerce_storefront.group_staff_" + key).id
            for key in ("homepage", "sales_reports", "images", "products", "shortages", "barcodes", "inventory", "orders", "call_center_manager", "messages", "offers", "seo_add", "seo_review", "website_tools")
        ])

    @api.model
    def _validate_operation_commands(self, commands):
        allowed = set(self._operation_groups().ids)
        for command in commands:
            if command[0] == fields.Command.SET:
                valid = set(command[2]).issubset(allowed)
            elif command[0] in (fields.Command.LINK, fields.Command.UNLINK):
                valid = command[1] in allowed
            else:
                valid = command[0] == fields.Command.CLEAR
            if not valid:
                raise AccessError(_("Select only the listed storefront operations."))

    @api.onchange("operation_ids")
    def _onchange_call_center_role(self):
        employee = self.env.ref("ab_ecommerce_storefront.group_staff_orders")
        manager = self.env.ref("ab_ecommerce_storefront.group_staff_call_center_manager")
        if employee in self.operation_ids and manager in self.operation_ids:
            previous = self._origin.operation_ids
            self.operation_ids -= employee if manager not in previous else manager

    @api.model_create_multi
    def create(self, vals_list):
        for values in vals_list:
            self._validate_operation_commands(values.get(
                "operation_ids", self.env.context.get("default_operation_ids", []),
            ))
        return super().create(vals_list)

    def write(self, values):
        self._validate_operation_commands(values.get("operation_ids", []))
        return super().write(values)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can manage staff users here."))
        user_id = self.env.context.get("default_user_id")
        account_id = self.env.context.get("default_account_id")
        if user_id or account_id:
            if user_id:
                target = self.env["res.users"].with_context(active_test=False).browse(user_id).exists()
                target._check_storefront_staff_admin()
            else:
                account = self.env["ab_ecommerce_staff_account"].browse(account_id)
                account._check_manage_access()
                target = account.user_id
            values.update({
                "user_id": target.id,
                "account_id": account_id,
                "name": target.name,
                "login": target.login,
                "email": target.email,
                "active": target.active,
                "operation_ids": [fields.Command.set((target.group_ids & self._operation_groups()).ids)],
                "login_from_anywhere": self.env.ref("ab_store.ab_login_from_anywhere") in target.all_group_ids,
            })
        return values

    def action_save_password(self):
        self.ensure_one()
        if not self.user_id:
            raise AccessError(_("This account cannot be managed from this screen."))
        self.user_id._check_storefront_staff_admin()
        if not self.new_password or not self.confirm_password:
            raise ValidationError(_("Enter and confirm a new password."))
        if self.new_password != self.confirm_password:
            raise ValidationError(_("The passwords do not match."))
        self.user_id._change_password(self.new_password)
        self.sudo().unlink()
        return {"type": "ir.actions.act_window_close"}

    def action_create_user(self):
        return self.action_save_user()

    def action_save_user(self):
        self.ensure_one()
        actor = self.env.user
        if not actor.has_group("base.group_system"):
            raise AccessError(_("Only administrators can manage staff users here."))
        name = (self.name or "").strip()
        login = (self.login or "").strip()
        email = (self.email or "").strip()
        if not name or not login or not email:
            raise ValidationError(_("Name, login, and email are required."))
        if self.new_password or self.confirm_password:
            if self.new_password != self.confirm_password:
                raise ValidationError(_("The passwords do not match."))
        allowed = self._operation_groups()
        if self.operation_ids - allowed:
            raise AccessError(_("Select only the listed storefront operations."))
        groups = self.operation_ids | self.env.ref("ab_ecommerce_storefront.group_staff_operations")
        login_anywhere = self.env.ref("ab_store.ab_login_from_anywhere")
        values = {
            "name": name,
            "login": login,
            "email": email,
            "active": self.active,
        }
        if self.user_id or self.account_id:
            if self.user_id:
                target = self.user_id.with_context(active_test=False)
                target._check_storefront_staff_admin()
            else:
                self.account_id._check_manage_access()
                target = self.account_id.user_id
            retained = target.group_ids - allowed
            values["group_ids"] = [fields.Command.set((retained | groups).ids)]
            target.sudo().write(values)
        else:
            company = self.env.company
            if company not in actor.company_ids:
                raise AccessError(_("You cannot create a staff user for this company."))
            values.update({
                "company_id": company.id,
                "company_ids": [fields.Command.set(company.ids)],
                "group_ids": [fields.Command.set((groups | login_anywhere).ids)],
            })
            target = self.env["res.users"].sudo().with_company(company).with_context(
                no_reset_password=bool(self.new_password)
            ).create(values)
            self.env["ab_ecommerce_staff_account"].sudo().create({
                "user_id": target.id,
                "owner_id": actor.id,
                "company_id": company.id,
            })
        if self.new_password:
            target._change_password(self.new_password)
        invitation_failed = (
            not (self.user_id or self.account_id) and not self.new_password and not target.partner_id.signup_type
        )
        action = self.env.ref("ab_ecommerce_storefront.action_staff_accounts").sudo().read()[0]
        self.sudo().unlink()
        if invitation_failed:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Staff user created"),
                    "message": _("No invitation email was sent. Check outgoing email, then use Send Password Link."),
                    "type": "warning",
                    "sticky": True,
                    "next": action,
                },
            }
        return action
