from odoo import models, fields, tools


class AbdinAttendanceView(models.Model):
    _name = 'ab_hr_attendance_view'
    _auto = False
    _description = "Attendance View with Rules Applied"

    employee_id = fields.Many2one('ab_hr_employee', string="Employee")
    store_id = fields.Many2one('ab_store', string="Store")
    employee_name = fields.Char(string="Employee Name")
    store_name = fields.Char(string="Store Name")
    check_in_time = fields.Datetime(string="Check In Time")
    check_out_time = fields.Datetime(string="Check Out Time")

    def init(self):
        tools.drop_view_if_exists(self._cr, 'ab_hr_attendance_view')
        self._cr.execute("""CREATE VIEW ab_hr_attendance_view AS
WITH ordered_attendance AS (
    SELECT
        *,
        LAG(check_type) OVER (
            PARTITION BY employee_id, store_id
            ORDER BY check_time
        ) AS prev_check_type,
        LAG(check_time) OVER (
            PARTITION BY employee_id, store_id
            ORDER BY check_time
        ) AS prev_check_time
    FROM ab_hr_attendance_log
),
valid_checkins AS (
    SELECT *
    FROM ordered_attendance
    WHERE
        check_type = 'in'
        AND (
            prev_check_type IS NULL
            OR prev_check_type = 'out'
            OR check_time - prev_check_time > INTERVAL '20 HOURS'
        )
),
checkout_pairs AS (
    SELECT
        vc.employee_id,
        vc.store_id,
        vc.check_time AS check_in_time,
        (
            SELECT MIN(log.check_time)
            FROM ab_hr_attendance_log log
            WHERE
                log.employee_id = vc.employee_id
                AND log.store_id = vc.store_id
                AND log.check_time > vc.check_time
                AND log.check_time <= (vc.check_time + INTERVAL '20 HOURS')
                AND log.check_type = 'out'
        ) AS check_out_time
    FROM valid_checkins vc
)
SELECT
    row_number() OVER (ORDER BY cp.employee_id, cp.store_id, cp.check_in_time) AS id,
    cp.employee_id,
    cp.store_id,
    e.name AS employee_name,
    s.name AS store_name,
    cp.check_in_time,
    cp.check_out_time
FROM checkout_pairs cp
JOIN ab_hr_employee e ON cp.employee_id = e.id
JOIN ab_store s ON cp.store_id = s.id;
        """)
