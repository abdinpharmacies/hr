from odoo import api, fields, models
from odoo.tools.translate import _


class ResUsers(models.Model):
    _inherit = 'res.users'

    ab_employee_ids = fields.One2many('ab_hr_employee',
                                      'user_id',
                                      string='Employees')

    ab_department_ids = fields.One2many('ab_hr_department',
                                        'user_id',
                                        string='Department')


class AbContracts(models.Model):
    _name = 'ab_contracts'
    _description = 'ab_contracts'

    name = fields.Char()


class AbHrJobWizard(models.Model):
    _name = 'ab_hr_job_wizard'
    _description = 'ab_hr_job_wizard'

    name = fields.Char()
