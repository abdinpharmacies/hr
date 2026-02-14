# -*- coding: utf-8 -*-
from datetime import date, datetime
from email.policy import default
from multiprocessing.dummy import Value
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError
from odoo import models, fields, api


class hrabdin(models.Model):
    _name = 'ab_hr_application'
    _description = "Abdin HR Applicants"

    name = fields.Char(required=True)
    national_identity = fields.Char(required=True)
    military_status = fields.Selection(
        selection=[('perform', 'Perform'),
                   ('did_not_perform', 'Did not perform '),
                   ('delayed', 'Delayed'),
                   ('exempt', 'exempt'),
                   ('unrequired', 'unrequired')],
        required=True)
    birth_date = fields.Date(required=True)
    city_id = fields.Many2one('ab_city', required=True, domain="[('state_id','=',governorate_id)]")
    governorate_id = fields.Many2one('res.country.state', required=True)
    address = fields.Char(required=True)
    religion = fields.Selection(
        selection=[('muslim', 'Muslim'),
                   ('christian', 'Christian'),
                   ('jewish', 'Jewish'), ('undefined', 'Undefined')],
        required=True)
    mobile = fields.Char(required=True)
    telephone = fields.Char()
    email = fields.Char()
    gender = fields.Selection(selection=[('male', 'Male'), ('female', 'Female')], required=True)
    qualification = fields.Char(required=True)
    nationality = fields.Many2one('res.country', default=lambda self: self._get_nationality_default(), required=True)
    graduate_date = fields.Date(required=True)
    marital_status = fields.Selection(
        selection=[('single', 'Single'),
                   ('married', 'Married'),
                   ('divorced', 'Divorced'),
                   ('widower', 'Widower')],
        required=True)
    experience_ids = fields.One2many('ab_hr_experience', 'applicant_id')
    trainingcourses_ids = fields.One2many('ab_hr_course', 'applicant_id')
    type_of_form = fields.Selection(selection=[('recruit', 'Recruit'), ('training', 'Training')], required=True)
    required_job = fields.Many2one('ab_hr_job', required=True)
    expected_salary = fields.Integer(required=True)
    bconnect_experience = fields.Boolean()
    morning = fields.Boolean(default=True)
    evening = fields.Boolean(default=True)
    after_midnight = fields.Boolean(default=True)
    Interviews_ids = fields.One2many('ab_hr_interview', 'applicant_id')
    last_action = fields.Selection(selection=[
        ('accepted_job_offer', 'Accepted Job Offer'),
        ('accepted_short_list', 'Accepted Short List'),
        ('accepted_waiting_list', 'Accepted Waiting List'),
        ('training', 'Training'),
        ('advanced_training', 'Advanced Training'),
        ('duplicated_training', 'Duplicated Training'),
        ('re_appraisal_interview', 'Re-Appraisal Interview'),
        ('archived', 'Archived'),
        ('s_list', 'S.List'),
        ('rejected', 'Rejected')
    ], compute="_get_action_default")
    applicant_status = fields.Selection(
        selection=[('current_employee', 'Current employee'),
                   ('former_employee', 'Former employee')],
        compute=lambda self: self._get_applicant_status())

    def _get_nationality_default(self):
        egypt = self.env['res.country'].sudo().search(
            [('name', 'ilike', 'Egy')], limit=1)
        return egypt.id

    # _sql_constraints = [
    #     ('unique_Aplicant', 'unique (name,type_of_form,required_job)', 'Name must be unique!'),
    # ]

    @api.depends("Interviews_ids", "Interviews_ids.action", "Interviews_ids.interview_date", "Interviews_ids.applicant_id")
    def _get_action_default(self):
        for record in self:
            record.last_action = self.env['ab_hr_interview'].sudo().search([('applicant_id', '=', record.id)],
                                                                           order='interview_date desc',
                                                                           limit=1).action
            print(record.last_action)

    @api.constrains('name', 'national_identity', 'birth_date', 'mobile', 'experience_ids', 'expected_salary', 'morning',
                    'evening', 'after_midnight')
    def _check_record(self):
        for record in self:
            age = relativedelta(datetime.today(), record.birth_date).years
            # if len(record.name.split()) < 4:
            #     raise ValidationError("Invalid Name-Please Enter a Full Name")
            # if len(record.national_identity) != 14:
            #     raise ValidationError("Invalid National Identity")
            # if age < 18:
            #     raise ValidationError("Invalid Birth Date-Age Must Be Over 18 Years Old")
            # if len(record.mobile) != 11:
            #     raise ValidationError("Invalid mobile Number")
            # if record.expected_salary > 100000:
            #     raise ValidationError("The maximum salary is 100000")
            # if record.morning != True and record.evening != True and record.after_midnight != True:
            #     raise ValidationError("Please select At least one work shift")

    def _get_applicant_status(self):
        for record in self:
            employee = self.env['ab_hr_employee'].sudo().search([('national_identity', '=', record.national_identity)],
                                                                limit=1)
            if employee:
                if employee.active:
                    record.applicant_status = 'current_employee'
                else:
                    record.applicant_status = 'former_employee'
            else:
                record.applicant_status = False
