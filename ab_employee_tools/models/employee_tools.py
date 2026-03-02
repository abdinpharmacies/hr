from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class EmployeeTools(models.Model):
    _name = "ab_employee_tools_employee_tools"
    _description = "Employee Tools"
    _inherit = ["abdin_telegram"]

    user_id = fields.Many2one(
        "res.users",
        string="User",
        default=lambda self: self.env.user,
        readonly=True,
        required=True,
    )
    employee_id = fields.Many2one(
        "ab_hr_employee",
        string="Employee",
        required=True,
    )
    employee_code = fields.Char(
        related="employee_id.costcenter_id.code",
        string="Employee Code",
        store=True,
    )
    department_id = fields.Many2one(
        related="employee_id.department_id",
        string="Department",
        store=True,
    )
    job_id = fields.Many2one(
        related="employee_id.job_id",
        string="Job Title",
        store=True,
    )
    status = fields.Selection(
        [
            ("delivered", "Delivered"),
            ("not_delivered", "Not Delivered"),
        ],
        default="not_delivered",
        required=True,
    )
    delivery_date = fields.Date(string="Delivery Date")
    receipt_date_from_company = fields.Date(string="Receipt Date From Company")
    line_ids = fields.One2many(
        "ab_employee_tools_employee_tools_line",
        "employee_tools_id",
        string="Tools",
    )
    termination_date = fields.Date(
        string="Termination Date",
        compute="_compute_termination_date",
        store=False,
    )
    termination_notified = fields.Boolean(default=False)
    notes = fields.Text()

    @api.depends("employee_id", "delivery_date")
    def _compute_display_name(self):
        for rec in self:
            employee_name = rec.employee_id.name or ""
            delivery_date = rec.delivery_date or ""
            display_name = f"{employee_name} - {delivery_date}".strip(" -")
            rec.display_name = display_name or _("Employee Tools")

    @api.depends("employee_id", "employee_id.internal_working_employee")
    def _compute_termination_date(self):
        for rec in self:
            if rec.employee_id and not rec.employee_id.internal_working_employee:
                rec.termination_date = max(rec.employee_id.job_occupied_ids.mapped('termination_date'))
            else:
                rec.termination_date = False

    def action_submit(self):
        self._check_delivery_allowed()
        for rec in self:
            rec.status = "delivered"

    def _check_delivery_allowed(self):
        terminated = self.filtered(lambda r: r.termination_date)
        if terminated:
            raise ValidationError(
                _("Cannot deliver tools to an employee with a termination date set.")
            )

    def _notify_termination_if_needed(self):
        for rec in self:
            if rec.termination_date and not rec.termination_notified:
                before = "<b>##### Employee Termination #####</b>\n\n"
                msg = (
                    f"<div>Employee: {rec.employee_id.name}</div>"
                    f"<div>Termination Date: {rec.termination_date}</div>"
                )
                after = f"\n\nBy {self.env.user.name}"
                rec.send_by_bot(
                    rec.get_chat_id("telegram_employee_tools_group_chat_id"),
                    msg=msg,
                    before=before,
                    after=after,
                    attachment=None,
                )
                rec.termination_notified = True

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        for rec in recs:
            if rec.termination_date and (rec.status == "delivered" or rec.delivery_date):
                raise ValidationError(
                    _("Cannot deliver tools to an employee with a termination date set.")
                )
        recs._notify_termination_if_needed()
        return recs

    def write(self, vals):
        if (
            vals.get("status") == "delivered"
            or ("delivery_date" in vals and vals.get("delivery_date"))
        ):
            self._check_delivery_allowed()
        res = super().write(vals)
        if "employee_id" in vals or "termination_date" in vals:
            for rec in self:
                if not rec.termination_date:
                    rec.termination_notified = False
        self._notify_termination_if_needed()
        return res
