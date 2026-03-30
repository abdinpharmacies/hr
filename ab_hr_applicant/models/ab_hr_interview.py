from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AbdinInterviews(models.Model):
    _name = "ab_hr_interview"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Abdin HR Interviews"

    applicant_id = fields.Many2one(
        'ab_hr_application',
        required=True,
        context={'interview_applicant_lookup': True},
        tracking=True,
    )
    interviewer_id = fields.Many2one('ab_hr_employee', required=True, tracking=True)
    interview_date = fields.Datetime(required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    required_job_id = fields.Many2one(
        'ab_required_job',
        related='applicant_id.required_job_id',
        string="Required Job",
    )
    type_of_form = fields.Selection(related='applicant_id.type_of_form', string="Type of Form")
    can_register_result = fields.Boolean(compute="_compute_can_register_result")

    action = fields.Selection(
        selection=[('accepted_job_offer', 'Accepted-Job Offer'),
                   ('accepted_short_list', 'Accepted-Short List'),
                   ('accepted_waiting_list', 'Accepted-Waiting List'),
                   ('training', 'Training'),
                   ('s_list', 'S.List'),
                   ('rejected', 'Rejected'),
                   ('archived', 'Archived'),
                   ('advanced_training', 'Advanced Training'),
                   ('duplicated_training', 'Duplicated Training'),
                   ('re_appraisal_interview', 'Re-Appraisal Interview')],
        tracking=True,
    )

    store_id = fields.Many2one('ab_store', tracking=True)
    starting_date = fields.Date(tracking=True)
    ending_date = fields.Date(tracking=True)
    from_hour = fields.Float(tracking=True)
    to_hour = fields.Float(tracking=True)
    note = fields.Text(string="Notes", tracking=True)

    def _is_result_admin_user(self):
        user = self.env.user
        return (
            self.env.su
            or user.has_group("base.group_system")
            or user.has_group("ab_hr.group_ab_hr_manager")
            or user.has_group("ab_hr.group_ab_hr_admin")
        )

    def _is_secretary_or_co_limited_user(self):
        user = self.env.user
        if self._is_result_admin_user():
            return False

        is_secretary_only = (
            user.has_group("ab_hr.group_ab_hr_secretary")
            and not user.has_group("ab_hr.group_ab_hr_recruiter")
            and not user.has_group("ab_hr.group_ab_hr_personnel_spec")
            and not user.has_group("ab_hr.group_ab_hr_co")
        )
        is_co = user.has_group("ab_hr.group_ab_hr_co")
        return is_secretary_only or is_co

    def _is_recruiter_limited_user(self):
        if self._is_result_admin_user():
            return False

        user = self.env.user
        return (
            user.has_group("ab_hr.group_ab_hr_recruiter")
            and not user.has_group("ab_hr.group_ab_hr_personnel_spec")
            and not user.has_group("ab_hr.group_ab_hr_co")
        )

    def _can_set_result_for_record(self):
        self.ensure_one()
        if self._is_secretary_or_co_limited_user():
            return False

        if self._is_recruiter_limited_user():
            return bool(self.interviewer_id.user_id == self.env.user)

        return True

    def _compute_can_register_result(self):
        for rec in self:
            rec.can_register_result = rec._can_set_result_for_record()

    # _sql_constraints = [
    #     ('unique_Interview', 'unique (applicant_id,interview_date)', 'Interview must be unique!'),
    # ]

    @api.model_create_multi
    def create(self, vals_list):
        user = self.env.user
        is_recruiter_limited = self._is_recruiter_limited_user()
        for vals in vals_list:
            if not vals.get("action"):
                continue

            if self._is_secretary_or_co_limited_user():
                raise ValidationError(_("You are not allowed to set an interview result."))

            if is_recruiter_limited:
                interviewer_id = vals.get("interviewer_id")
                interviewer = self.env["ab_hr_employee"].browse(interviewer_id) if interviewer_id else False
                if not interviewer or interviewer.user_id != user:
                    raise ValidationError(_("Recruiters can set an interview result only for interviews assigned to them."))
        return super().create(vals_list)

    def write(self, vals):
        if self._is_secretary_or_co_limited_user():
            if self.filtered("action"):
                raise ValidationError(_("You can only edit interviews without a result."))
            if vals.get("action"):
                raise ValidationError(_("You are not allowed to set an interview result."))

        if vals.get("action") and self._is_recruiter_limited_user():
            user = self.env.user
            if vals.get("interviewer_id"):
                interviewer = self.env["ab_hr_employee"].browse(vals["interviewer_id"])
                if interviewer.user_id != user:
                    raise ValidationError(_("Recruiters can set an interview result only for interviews assigned to them."))
            elif self.filtered(lambda rec: rec.interviewer_id.user_id != user):
                raise ValidationError(_("Recruiters can set an interview result only for interviews assigned to them."))

        return super().write(vals)

    def _reset_training_fields(self):
        self.store_id = False
        self.starting_date = False
        self.ending_date = False
        self.from_hour = 0.0
        self.to_hour = 0.0

    @api.onchange('interview_date', 'action')
    def _onchange_interview_date(self):
        for rec in self:
            if not rec.interview_date:
                continue

            now = fields.Datetime.now()

            if rec.interview_date > now:
                rec._reset_training_fields()
                if rec.action:
                    rec.action = False
                    return {
                        'warning': {
                            'title': _("Invalid Action"),
                            'message': _("You cannot set an interview result before the interview date."),
                        }
                    }

            if rec.action == 'accepted_job_offer':
                rec._reset_training_fields()

            if rec.action in ('accepted_short_list', 'accepted_waiting_list', 'rejected',
                              'archived', 'advanced_training', 're_appraisal_interview'):
                rec._reset_training_fields()

    def action_interview_result_wizard(self):
        self.ensure_one()
        if self._is_secretary_or_co_limited_user():
            raise ValidationError(_("You are not allowed to set an interview result."))
        if self._is_recruiter_limited_user() and not self._can_set_result_for_record():
            raise ValidationError(_("Recruiters can set an interview result only for interviews assigned to them."))

        return {
            "type": "ir.actions.act_window",
            "name": _("Register Result"),
            "res_model": "ab_hr_interview_result_wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_interview_id": self.id,
                "default_applicant_id": self.applicant_id.id,
                "default_interviewer_id": self.interviewer_id.id,
            },
        }
