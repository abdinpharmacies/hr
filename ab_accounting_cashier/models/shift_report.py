from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.addons.ab_sales_cashier.models.journal import amount


class ShiftReport(models.Model):
    _name = 'ab_accounting_cashier_report'
    _description = 'Cashier Shift Report'
    _order = 'id desc'
    _rec_name = 'date_from'

    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Generated')], default='draft', required=True, readonly=True)
    timezone = fields.Char(readonly=True)
    line_ids = fields.One2many('ab_accounting_cashier_report_line', 'report_id', readonly=True)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for report in self:
            if report.date_from > report.date_to:
                raise ValidationError(_('Start date must not be after end date.'))

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('line_ids') or vals.get('state', 'draft') != 'draft' for vals in vals_list):
            raise UserError(_('Report results are generated from cashier journals.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'line_ids', 'state', 'timezone'} & vals.keys() or self.filtered(lambda r: r.state == 'done'):
            raise UserError(_('Saved report results cannot be changed. Create a new report.'))
        return super().write(vals)

    def action_generate(self):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'draft':
            raise UserError(_('Saved report results cannot be changed. Create a new report.'))
        tzname = self.env.context.get('tz') or self.env.user.tz or 'UTC'
        tz = pytz.timezone(tzname)
        start = tz.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        end = tz.localize(datetime.combine(self.date_to + timedelta(days=1), time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        closes = self.env['ab_sales_cashier_header'].search([
            ('entry_type', '=', 'handover'), ('state', '=', 'posted'),
            ('payment_date', '>=', start), ('payment_date', '<', end),
            ('store_id.sales_company_id', '=', self.company_id.id),
        ], order='payment_date, id')
        if not closes:
            raise UserError(_('No posted shift closings were found for this period.'))
        prepared = closes._close_report_rows()
        errors = [f"{close.reference}: {prepared[close.id]['warning']}" for close in closes if prepared[close.id]['warning']]
        if errors:
            raise UserError('\n'.join(errors))
        lines = self.env['ab_sales_cashier_line'].search([
            ('header_id.state', '=', 'posted'),
            '|', ('header_id', 'in', closes.ids), ('handover_id', 'in', closes.ids),
        ])
        sales, variances = defaultdict(Decimal), defaultdict(Decimal)
        for line in lines:
            account = line.account_id
            if account.account_type not in ('cash', 'wallet'):
                continue
            category = 'cash' if account.is_cash else account.close_report_category
            if not category:
                raise UserError(_('Configure the Visa/Wallet category for account: %s', account.name))
            if line.header_id.entry_type == 'handover' and line.line_type == 'variance':
                variances[line.header_id.id, category] += amount(line.amount)
            elif line.header_id.entry_type == 'payment' and line.line_type == 'payment' and line.handover_id:
                sales[line.handover_id.id, category] += amount(line.amount)
        commands = []
        for close in closes:
            values = dict(handover_id=close.id, store_id=close.store_id.id,
                          branch_code=str(close.store_id.code), branch_name=close.store_id.name,
                          shift_serial=close.shift_serial, payment_date=close.payment_date,
                          cashier_name=close.employee_id.name or '', cashier_code=close.employee_id.accid or '',
                          job_title=close.employee_id.job_id.name or '', notes=close.notes or '',
                          account_details=close.report_account_details)
            for category in ('cash', 'visa', 'wallet'):
                for key in ('expected', 'declared'):
                    values[f'{category}_{key}'] = float(prepared[close.id]['totals'][category][key])
                values[f'{category}_difference'] = float(variances[close.id, category])
                values[f'{category}_sales'] = float(sales[close.id, category])
            values['total_difference'] = sum(values[f'{category}_difference'] for category in ('cash', 'visa', 'wallet'))
            commands.append(fields.Command.create(values))
        super(ShiftReport, self.sudo()).write({'line_ids': commands, 'state': 'done', 'timezone': tzname})
        return True

    def action_export_shift_excel(self):
        self.check_access('read')
        if any(report.state != 'done' for report in self):
            raise UserError(_('Generate the report before exporting.'))
        return self.env.ref('ab_accounting_cashier.shift_close_xlsx').report_action(self, config=False)


class ShiftReportLine(models.Model):
    _name = 'ab_accounting_cashier_report_line'
    _description = 'Cashier Shift Report Line'
    _order = 'payment_date, id'

    report_id = fields.Many2one('ab_accounting_cashier_report', required=True, ondelete='restrict')
    company_id = fields.Many2one(related='report_id.company_id', store=True)
    handover_id = fields.Many2one('ab_sales_cashier_header', required=True, ondelete='restrict')
    store_id = fields.Many2one('ab_store', required=True, ondelete='restrict')
    branch_code = fields.Char()
    branch_name = fields.Char()
    shift_serial = fields.Integer()
    payment_date = fields.Datetime(string='Closing Date')
    cashier_name = fields.Char()
    cashier_code = fields.Char()
    job_title = fields.Char()
    notes = fields.Char()
    account_details = fields.Html(sanitize=True)
    total_difference = fields.Float(digits=(18, 2))
    cash_expected = fields.Float(string='Expected Cash', digits=(18, 2))
    cash_declared = fields.Float(string='Declared Cash', digits=(18, 2))
    cash_difference = fields.Float(string='Difference Cash', digits=(18, 2))
    cash_sales = fields.Float(string='Incoming Sales Cash', digits=(18, 2))
    visa_expected = fields.Float(string='Expected Visa', digits=(18, 2))
    visa_declared = fields.Float(string='Declared Visa', digits=(18, 2))
    visa_difference = fields.Float(string='Difference Visa', digits=(18, 2))
    visa_sales = fields.Float(string='Incoming Sales Visa', digits=(18, 2))
    wallet_expected = fields.Float(string='Expected Wallet', digits=(18, 2))
    wallet_declared = fields.Float(string='Declared Wallet', digits=(18, 2))
    wallet_difference = fields.Float(string='Difference Wallet', digits=(18, 2))
    wallet_sales = fields.Float(string='Incoming Sales Wallet', digits=(18, 2))
