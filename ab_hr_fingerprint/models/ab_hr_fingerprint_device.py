from datetime import datetime, timedelta
from odoo import models, fields
from odoo.tools.translate import _
import pytz
from odoo.exceptions import UserError
from contextlib import contextmanager
import logging

try:
    from zk import ZK
except ImportError as e:
    raise UserError(_("Pyzk module not Found. Please install it with 'pip3 install pyzk'."))

_logger = logging.getLogger(__name__)


class AbdinFingerPrintDevice(models.Model):
    _name = 'ab_hr_fingerprint_device'
    _description = 'Abdin fingerprint Device'

    name = fields.Char(string="IP Address", required=True)
    store_id = fields.Many2one('ab_store', required=True)
    port = fields.Integer(string="Port", default=4370)
    connection_password = fields.Integer(default=36925)
    serial_number = fields.Char(string="Serial Number", readonly=True)
    last_sync = fields.Datetime(string="Last Sync Time", readonly=True)

    def sync_attendance(self):
        for device in self:
            _logger.info(f'Connecting to device {device.name}:{device.port}')
            machine_ip = device.name
            zk_port = device.port
            timeout = 30
            zk = ZK(machine_ip, port=zk_port, timeout=timeout, password=36925, force_udp=False, ommit_ping=False)
            with self.connect_zk(zk) as conn:
                try:
                    attendance = conn.get_attendance() or []
                except Exception as ex:
                    _logger.error(f"conn.get_attendance() Error: {repr(ex)} ")
                    return False

                logs = []
                for att in attendance:
                    attendance_time = att.timestamp
                    attendance_time = datetime.strptime(
                        attendance_time.strftime('%Y-%m-%d %H:%M:%S'),
                        '%Y-%m-%d %H:%M:%S')
                    local_tz = pytz.timezone(
                        self.env.user.partner_id.tz or 'GMT')
                    local_dt = local_tz.localize(attendance_time, is_dst=None)
                    utc_dt = local_dt.astimezone(pytz.utc)
                    utc_dt = utc_dt.strftime("%Y-%m-%d %H:%M:%S")
                    attendance_time = datetime.strptime(
                        utc_dt, "%Y-%m-%d %H:%M:%S")
                    attendance_time = fields.Datetime.to_string(attendance_time)
                    logs.append({
                        'accid': att.user_id,
                        'check_time': attendance_time,
                        'check_type': 'in' if att.punch == 0 else 'out',
                    })
                device.serial_number = conn.get_serialnumber()
                self.process_attendance_data(logs, device.serial_number, device.store_id)
                _logger.info(f'Connecting to device good {attendance_time}-{att.user_id}-{len(attendance)}')

    def process_attendance_data(self, logs, serial_number, store_id):
        AttendanceLog = self.env['ab_hr_attendance_log']
        last_att_log = AttendanceLog.search(
            ['serial_number', '=', serial_number],
            order='check_time desc', limit=1).check_time
        max_allowed_time = datetime.now() + timedelta(minutes=5)
        for log in logs:
            if log['check_time'] > last_att_log and log['check_time'] < max_allowed_time:
                employee = self.env['ab_hr_employee'].search([('accid', '=', log['accid'])], limit=1)
                if employee:
                    existing_log = AttendanceLog.search([
                        ('employee_id', '=', employee.id),
                        ('check_time', '=', log['check_time']),
                        ('check_type', '=', log['check_type']),
                        ('device_serial', '=', serial_number),
                        ('store_id', '=', store_id.id),
                    ], limit=1)
                    if not existing_log:
                        AttendanceLog.create({
                            'employee_id': employee.id,
                            'check_time': log['check_time'],
                            'check_type': log['check_type'],
                            'device_serial': serial_number,
                            'store_id': store_id.id,
                        })
                    else:

                        _logger.warning(
                            f"Attendance log already exists for employee {employee.id} at {log['check_time']}")
                else:
                    _logger.warning(f"No employee found for accid: {log['accid']}")

    @contextmanager
    def connect_zk(self, zk):
        conn = None
        try:
            conn = zk.connect()
            yield conn
        finally:
            if conn:
                conn.disconnect()
