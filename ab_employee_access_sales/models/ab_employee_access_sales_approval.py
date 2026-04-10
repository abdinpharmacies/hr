from odoo import api, fields, models


class AbSalesHrApproval(models.Model):
    _name = "ab_employee_access_sales_approval"
    _description = "Sales HR Manager Approval"
    _order = "approved_at desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    approval_token = fields.Char(required=True, copy=False, index=True)
    session_id = fields.Many2one("ab_employee_access_sales_pos_session", required=True, index=True, ondelete="cascade")
    shift_id = fields.Many2one("ab_employee_access_sales_shift", index=True)
    store_id = fields.Many2one("ab_store", required=True, index=True)
    service_user_id = fields.Many2one("res.users", required=True, index=True)

    employee_id = fields.Many2one("ab_hr_employee", required=True, index=True)
    profile_id = fields.Many2one("ab_employee_access", index=True)
    manager_employee_id = fields.Many2one("ab_hr_employee", required=True, index=True)

    operation_type = fields.Selection(
        [
            ("discount", "Discount"),
            ("return", "Return"),
            ("cancel", "Cancel"),
            ("price_change", "Price Change"),
            ("unlock", "Unlock"),
        ],
        required=True,
        index=True,
    )
    details_json = fields.Text()
    approved_at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    expires_at = fields.Datetime(required=True, index=True)
    used_at = fields.Datetime()
    state = fields.Selection(
        [
            ("approved", "Approved"),
            ("used", "Used"),
            ("expired", "Expired"),
        ],
        default="approved",
        required=True,
        index=True,
    )

    _approval_token_key = models.Constraint(
        "UNIQUE(approval_token)",
        "Approval token must be unique.",
    )

    @api.depends("operation_type", "employee_id", "approved_at")
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.operation_type or 'approval'} / {rec.employee_id.display_name or '-'} / {rec.approved_at or ''}"

    def mark_used(self):
        self.filtered(lambda approval: approval.state == "approved").write({
            "state": "used",
            "used_at": fields.Datetime.now(),
        })
        return True

    def mark_expired(self):
        self.filtered(lambda approval: approval.state == "approved").write({"state": "expired"})
        return True
