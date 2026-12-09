import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


_DOCTOR_CODE = re.compile(r'[A-Za-z0-9]+')


class Doctor(models.Model):
    _name = 'ab_doctor'
    _description = 'Doctor'
    _order = 'name, id'

    name = fields.Char(required=True, index=True)
    code = fields.Char(required=True, index=True)
    phone = fields.Char(index=True)
    specialty = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _code_unique = models.UniqueIndex('(lower(code))', 'Doctor code must be unique.')

    @api.model
    def _normalize_doctor_values(self, values):
        vals = dict(values)
        if 'code' in vals:
            code = str(vals['code'] or '').strip()
            if not code:
                raise ValidationError(_('Doctor code is required.'))
            if not _DOCTOR_CODE.fullmatch(code):
                raise ValidationError(_('Doctor code must contain only English letters and digits.'))
            vals['code'] = code
        if 'specialty' in vals:
            specialty = str(vals['specialty'] or '').strip()
            if not specialty:
                raise ValidationError(_('Doctor specialty is required.'))
            vals['specialty'] = specialty
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._normalize_doctor_values(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._normalize_doctor_values(vals))

    @api.depends('code', 'name', 'specialty')
    def _compute_display_name(self):
        for doctor in self:
            doctor.display_name = ' - '.join(value for value in (doctor.code, doctor.name, doctor.specialty) if value)

    @api.model
    def _search_display_name(self, operator, value):
        domains = [fields.Domain(field, operator, value) for field in ('code', 'name', 'specialty')]
        combine = fields.Domain.AND if operator in fields.Domain.NEGATIVE_OPERATORS else fields.Domain.OR
        return combine(domains)
