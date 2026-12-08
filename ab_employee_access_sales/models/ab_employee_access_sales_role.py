from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AbSalesHrRole(models.Model):
    _name = "ab_employee_access_sales_role"
    _inherit = 'ab_employee_access_sales_role'
    _order = "sequence, name, id"

    allow_return = fields.Boolean(string="Submit Sales Returns")

    allow_transfer_screen = fields.Boolean(string="View Transfers")
    allow_transfer_request = fields.Boolean(string="Request Transfers")
    allow_transfer_dispatch = fields.Boolean(string="Dispatch Transfers")
    allow_transfer_receive = fields.Boolean(string="Receive Transfers")
    allow_purchase_receipt_screen = fields.Boolean(string="View Purchase Receipts")
    allow_purchase_receipt_approve = fields.Boolean(string="Approve Purchase Receipts")
    allow_reconcile_shortage_stock = fields.Boolean(string="Reconcile Shortage Stock", default=False)

    def _branch_stock_permissions(self):
        self.ensure_one()
        return {
            "allow_transfer_screen": self.active and self.allow_transfer_screen,
            "allow_reconcile_shortage_stock": self.active and self.allow_reconcile_shortage_stock,
            "allow_transfer_request": self.active and self.allow_transfer_screen and self.allow_transfer_request,
            "allow_transfer_dispatch": self.active and self.allow_transfer_screen and self.allow_transfer_dispatch,
            "allow_transfer_receive": self.active and self.allow_transfer_screen and self.allow_transfer_receive,
            "allow_purchase_receipt_screen": self.active and self.allow_purchase_receipt_screen,
            "allow_purchase_receipt_approve": self.active and self.allow_purchase_receipt_screen and self.allow_purchase_receipt_approve,
        }

    @api.constrains(
        "pin_rotation_days",
    )
    def _check_limits(self):
        for rec in self:
            if rec.pin_rotation_days < 1:
                raise ValidationError("PIN rotation days must be at least 1.")

    def permission_payload(self):
        self.ensure_one()
        return {
            **self._branch_stock_permissions(),
            "allow_pos_screen": bool(self.allow_pos_screen),
            "allow_cashier_screen": bool(self.allow_cashier_screen),
            "allow_return_screen": bool(self.allow_return_screen),
            "allow_return": bool(self.allow_return_screen and self.allow_return),
            "pin_rotation_days": int(self.pin_rotation_days or 90),
        }
