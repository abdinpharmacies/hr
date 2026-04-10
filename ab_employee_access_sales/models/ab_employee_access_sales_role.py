import secrets

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AbSalesHrRole(models.Model):
    _name = "ab_employee_access_sales_role"
    _description = "Sales HR POS Role"
    _order = "sequence, name, id"

    name = fields.Char(required=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    allow_pos_screen = fields.Boolean(default=True)
    allow_cashier_screen = fields.Boolean(default=False)
    allow_return_screen = fields.Boolean(default=False)

    allow_sale = fields.Boolean(default=True)
    allow_return = fields.Boolean(default=False)
    allow_discount = fields.Boolean(default=False)
    allow_cancel = fields.Boolean(default=False)
    allow_change_price = fields.Boolean(default=False)
    allow_manager_approval = fields.Boolean(
        default=False,
        help="Allow this employee to approve sensitive operations using manager PIN.",
    )

    require_manager_for_return = fields.Boolean(default=True)
    require_manager_for_cancel = fields.Boolean(default=True)
    require_manager_for_price_change = fields.Boolean(default=False)

    discount_percent_limit = fields.Float(
        default=0.0,
        help="Discount percent allowed without manager PIN.",
    )
    discount_percent_with_manager_limit = fields.Float(
        default=0.0,
        help="Maximum discount percent allowed after manager approval.",
    )
    idle_lock_seconds = fields.Integer(default=600)
    pin_rotation_days = fields.Integer(default=90)

    profile_ids = fields.One2many("ab_employee_access", "pos_role_id")

    _code_key = models.Constraint(
        "UNIQUE(code)",
        "POS role code must be unique.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            values = dict(vals or {})
            if not values.get("code"):
                values["code"] = f"ROLE-{secrets.token_hex(3).upper()}"
            prepared.append(values)
        return super().create(prepared)

    @api.constrains(
        "discount_percent_limit",
        "discount_percent_with_manager_limit",
        "idle_lock_seconds",
        "pin_rotation_days",
    )
    def _check_limits(self):
        for rec in self:
            if rec.discount_percent_limit < 0:
                raise ValidationError("Discount percent limit must be zero or greater.")
            if rec.discount_percent_with_manager_limit < rec.discount_percent_limit:
                raise ValidationError("Manager discount limit must be greater than or equal to direct limit.")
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
            "allow_sale": bool(self.allow_sale),
            "allow_return": bool(self.allow_return),
            "allow_discount": bool(self.allow_discount),
            "allow_cancel": bool(self.allow_cancel),
            "allow_change_price": bool(self.allow_change_price),
            "allow_manager_approval": bool(self.allow_manager_approval),
            "require_manager_for_return": bool(self.require_manager_for_return),
            "require_manager_for_cancel": bool(self.require_manager_for_cancel),
            "require_manager_for_price_change": bool(self.require_manager_for_price_change),
            "discount_percent_limit": float(self.discount_percent_limit or 0.0),
            "discount_percent_with_manager_limit": float(self.discount_percent_with_manager_limit or 0.0),
            "idle_lock_seconds": int(self.idle_lock_seconds or 600),
            "pin_rotation_days": int(self.pin_rotation_days or 90),
        }
