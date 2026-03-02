from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class EmployeeToolsLine(models.Model):
    _name = "ab_employee_tools_employee_tools_line"
    _description = "Employee Tools Line"
    _order = "id"

    employee_tools_id = fields.Many2one(
        "ab_employee_tools_employee_tools",
        required=True,
        ondelete="cascade",
    )
    type_id = fields.Many2one(
        "ab_employee_tools.tools_type",
        string="Tool Type",
        required=True,
    )
    no_of_units = fields.Integer(string="No. of Units", required=True)
    size = fields.Selection(
        [
            ("small", "Small"),
            ("medium", "Medium"),
            ("large", "Large"),
            ("x_large", "X-Large"),
            ("xx_large", "XX-Large"),
            ("xxx_large", "XXX-Large"),
        ],
        string="Size",
    )
    price = fields.Float(related="type_id.price", string="Price", store=True)

    def _check_edit_allowed(self, employee_tools):
        if employee_tools.termination_date or employee_tools.status == "delivered":
            raise ValidationError(
                _("Cannot modify tools lines for a terminated or delivered record.")
            )

    @api.constrains("no_of_units")
    def _check_no_of_units(self):
        for rec in self:
            if rec.no_of_units < 0:
                raise ValidationError(_("No. of Units must be zero or positive."))

    def _adjust_inventory(self, tool_type, qty_delta):
        if not tool_type or qty_delta == 0:
            return
        new_qty = tool_type.qty_available + qty_delta
        if new_qty < 0:
            raise ValidationError(_("Not enough available units for this tool type."))
        tool_type.qty_available = new_qty

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            employee_tools = self.env["ab_employee_tools_employee_tools"].browse(
                vals.get("employee_tools_id")
            )
            if employee_tools:
                self._check_edit_allowed(employee_tools)
        recs = super().create(vals_list)
        for rec in recs:
            qty = rec.no_of_units or 0
            if qty:
                rec._adjust_inventory(rec.type_id, -qty)
        return recs

    def write(self, vals):
        for rec in self:
            rec._check_edit_allowed(rec.employee_tools_id)
            old_type = rec.type_id
            old_qty = rec.no_of_units or 0
            res = super(EmployeeToolsLine, rec).write(vals)
            new_type = rec.type_id
            new_qty = rec.no_of_units or 0
            if old_type == new_type:
                rec._adjust_inventory(new_type, old_qty - new_qty)
            else:
                rec._adjust_inventory(old_type, old_qty)
                rec._adjust_inventory(new_type, -new_qty)
        return True

    def unlink(self):
        for rec in self:
            rec._check_edit_allowed(rec.employee_tools_id)
            qty = rec.no_of_units or 0
            if qty:
                rec._adjust_inventory(rec.type_id, qty)
        return super().unlink()
