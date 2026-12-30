from odoo import fields, models, _
from odoo.exceptions import UserError


class ShiftCloseXlsx(models.AbstractModel):
    _name = 'report.ab_accounting_cashier.shift_close_xlsx'
    _inherit = 'report.report_xlsx.abstract'
    _description = 'Cashier Shift Excel'

    def _get_export_rows(self, reports):
        reports.check_access('read')
        if any(report.state != 'done' for report in reports):
            raise UserError(_('Generate the report before exporting.'))
        rows = []
        for line in reports.mapped('line_ids'):
            row = {key: line[key] for key in ('branch_code', 'branch_name', 'shift_serial', 'payment_date', 'cashier_name', 'cashier_code', 'job_title', 'notes')}
            row.update(store_id=line.store_id.id, available={g: True for g in ('cash', 'visa', 'wallet')},
                       totals={g: {key: line[f'{g}_{key}'] for key in ('expected', 'declared', 'difference')} for g in ('cash', 'visa', 'wallet')})
            rows.append(row)
        return rows

    def generate_xlsx_report(self, workbook, data, records):
        rows = self._get_export_rows(records)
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
        for index, row in enumerate(sorted(rows, key=lambda r: (r['payment_date'], r['store_id'], r['shift_serial'])), 1):
            totals = row['totals']
            values = {0: row['branch_code'], 1: row['branch_name'], 2: row['shift_serial'],
                      16: row['notes'], 18: row['cashier_name'], 19: row['cashier_code'], 20: row['job_title']}
            for col, value in values.items():
                if col == 2:
                    sheet.write_number(index, col, value)
                else:
                    sheet.write_string(index, col, str(value or ''))
            for category, col in [('cash', 3), ('visa', 7), ('wallet', 10)]:
                if row['available'][category]:
                    sheet.write_number(index, col, float(totals[category]['expected']), money)
                    sheet.write_number(index, col + 1, float(totals[category]['declared']), money)
                sheet.write_number(index, col + 2, totals[category]['difference'], money)
            sheet.write_blank(index, 13, None, money)
            n = index + 1
            sheet.write_formula(index, 14, f'=SUM(F{n},J{n},M{n},N{n})', money,
                                float(sum(totals[c]['difference'] for c in totals)))
            local_date = fields.Datetime.context_timestamp(self, row['payment_date']).replace(tzinfo=None)
            sheet.write_datetime(index, 17, local_date, date)
        sheet.autofilter(0, 0, len(rows), 20)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)


class LiveShiftCloseXlsx(ShiftCloseXlsx):
    _name = 'report.ab_accounting_cashier.live_shift_xlsx'
    _description = 'Live Cashier Shift Excel'

    def _get_export_rows(self, closes):
        closes.check_access('read')
        if any(close.entry_type != 'handover' for close in closes):
            raise UserError(_('Select shift closing entries only.'))
        reports = closes._close_report_rows()
        rows = []
        for close in closes:
            rows.append(dict(store_id=close.store_id.id, branch_code=str(close.store_id.code), branch_name=close.store_id.name,
                             shift_serial=close.shift_serial, payment_date=close.payment_date,
                             cashier_name=close.employee_id.name or '', cashier_code=close.employee_id.accid or '',
                             job_title=close.employee_id.job_id.name or '',
                             notes='\n'.join(filter(None, [close.notes, reports[close.id]['warning']])),
                             available=reports[close.id]['available'], totals=reports[close.id]['totals']))
        return rows
