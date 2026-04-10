from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AbSalesHrRole(models.Model):
    _name = "ab_employee_access_sales_role"
    _description = "Sales HR POS Role"
    _order = "sequence, name, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    allow_pos_screen = fields.Boolean(default=True)
    allow_cashier_screen = fields.Boolean(default=False)
    allow_return_screen = fields.Boolean(default=False)
    idle_lock_seconds = fields.Integer(default=600)
    pin_rotation_days = fields.Integer(default=90)

    profile_ids = fields.One2many("ab_employee_access", "pos_role_id")

    @api.constrains(
        "idle_lock_seconds",
        "pin_rotation_days",
    )
    def _check_limits(self):
        for rec in self:
            if rec.idle_lock_seconds < 15:
                raise ValidationError("Idle lock seconds must be at least 15.")
            if rec.pin_rotation_days < 1:
                raise ValidationError("PIN rotation days must be at least 1.")

    def permission_payload(self):
        self.ensure_one()
        return {
            "allow_pos_screen": bool(self.allow_pos_screen),
            "allow_cashier_screen": bool(self.allow_cashier_screen),
            "allow_return_screen": bool(self.allow_return_screen),
            "idle_lock_seconds": int(self.idle_lock_seconds or 600),
            "pin_rotation_days": int(self.pin_rotation_days or 90),
        }
