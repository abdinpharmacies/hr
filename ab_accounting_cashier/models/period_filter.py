from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CashierPeriodFilter(models.TransientModel):
    _name = 'ab_accounting_cashier_period_filter'
    _description = 'Cashier Report Period Filter'

    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True, default=fields.Date.context_today)

    @api.constrains('date_from', 'date_to')
    def _check_period(self):
        for period in self:
            if period.date_from > period.date_to:
                raise ValidationError(_('Start date must not be after end date.'))

    def action_apply(self):
        self.ensure_one()
        self.check_access('read')
        self._check_period()
        tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        start = tz.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        end = tz.localize(datetime.combine(self.date_to + timedelta(days=1), time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        action = self.env['ir.actions.actions']._for_xml_id('ab_accounting_cashier.live_shift_action')
        action['domain'] = [('entry_type', '=', 'handover'), ('state', '=', 'posted'),
                            ('payment_date', '>=', fields.Datetime.to_string(start)),
                            ('payment_date', '<', fields.Datetime.to_string(end))]
        return action
