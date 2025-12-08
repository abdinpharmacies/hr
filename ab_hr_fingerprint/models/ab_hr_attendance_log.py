from odoo import models, fields


class AbdinAttendanceLog(models.Model):
    _name = 'ab_hr_attendance_log'
    _description = 'abdin Attendance Log'

    employee_id = fields.Many2one('ab_hr_employee', string="Employee", required=True)
    check_time = fields.Datetime(string="Check Time", required=True)
    check_type = fields.Selection([('in', 'In'), ('out', 'Out')], string="Check Type", required=True)
    device_serial = fields.Char(string="Device Serial Number")
    store_id = fields.Many2one('ab_store', required=True, index=True)
    repl_db = fields.Integer(index=1, readonly=True)
    repl_rec_id = fields.Integer(index=True, string='Repl Record ID', readonly=1)
