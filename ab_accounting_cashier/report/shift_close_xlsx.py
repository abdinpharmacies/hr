from odoo import fields, models, _
from odoo.exceptions import UserError


class ShiftCloseXlsx(models.AbstractModel):
    _name = 'report.ab_accounting_cashier.shift_close_xlsx'
    _inherit = 'report.report_xlsx.abstract'
    _description = 'Cashier Shift Excel'

    def generate_xlsx_report(self, workbook, data, closes):
        closes.check_access('read')
        if any(report.state != 'done' for report in closes):
            raise UserError(_('Generate the report before exporting.'))
        closes = closes.mapped('line_ids')
        sheet = workbook.add_worksheet(_('Shift Closings'))
        sheet.right_to_left()
        sheet.freeze_panes(1, 3)
        headers = [
            _('Branch Code'), _('Branch Name'), _('Shift Number'),
            _('Expected Cash'), _('Declared Cash'), _('Cash Difference'), _('Close Batch Number'),
            _('Expected Visa'), _('Declared Visa'), _('Visa Difference'),
            _('Expected Wallet'), _('Declared Wallet'), _('Wallet Difference'),
            _('Manual Adjustments'), _('Total Difference'), _('Closing Error'), _('Notes'),
            _('Closing Date'), _('Cashier Name'), _('Cashier Code'), _('Job Title'),
        ]
        heading = workbook.add_format({'bold': True, 'bg_color': '#DCE6F1', 'text_wrap': True, 'border': 1})
        money = workbook.add_format({'num_format': '#,##0.00;[Red]-#,##0.00'})
        date = workbook.add_format({'num_format': 'yyyy-mm-dd hh:mm:ss'})
        sheet.set_column(0, 20, 20)
        sheet.set_column(16, 16, 40)
        sheet.set_column(17, 18, 25)
        sheet.set_row(0, 45)
        for col, title in enumerate(headers):
            sheet.write_string(0, col, title, heading)
        for index, close in enumerate(closes.sorted(lambda c: (c.payment_date, c.store_id.id, c.shift_serial)), 1):
            totals = {group: {key: close[f'{group}_{key}'] for key in ('expected', 'declared', 'difference')} for group in ('cash', 'visa', 'wallet')}
            values = {0: close.branch_code, 1: close.branch_name, 2: close.shift_serial,
                      16: close.notes or '', 18: close.cashier_name, 19: close.cashier_code,
                      20: close.job_title}
            for col, value in values.items():
                if col == 2:
                    sheet.write_number(index, col, value)
                else:
                    sheet.write_string(index, col, str(value or ''))
            for category, col in [('cash', 3), ('visa', 7), ('wallet', 10)]:
                sheet.write_number(index, col, float(totals[category]['expected']), money)
                sheet.write_number(index, col + 1, float(totals[category]['declared']), money)
                sheet.write_number(index, col + 2, totals[category]['difference'], money)
            sheet.write_blank(index, 13, None, money)
            n = index + 1
            sheet.write_formula(index, 14, f'=SUM(F{n},J{n},M{n},N{n})', money,
                                float(sum(totals[c]['difference'] for c in totals)))
            local_date = fields.Datetime.context_timestamp(closes, close.payment_date).replace(tzinfo=None)
            sheet.write_datetime(index, 17, local_date, date)
        sheet.autofilter(0, 0, len(closes), 20)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
