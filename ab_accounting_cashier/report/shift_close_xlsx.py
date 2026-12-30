import json
from pathlib import Path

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
        layout = json.loads(Path(__file__).with_name('sheet_layout.json').read_text())
        sheet = workbook.add_worksheet(layout['sheet_name'])
        sheet.right_to_left()
        headers = [
            _('Branch Code'), _('Branch Name'), _('Shift Number'),
            _('Expected Cash'), _('Declared Cash'), _('Cash Difference'), _('Close Batch Number'),
            _('Expected Visa'), _('Declared Visa'), _('Visa Difference'),
            _('Expected Wallet'), _('Declared Wallet'), _('Wallet Difference'),
            _('Manual Adjustments'), _('Total Difference'), _('Closing Error'), _('Notes'),
            _('Closing Date'), _('Cashier Name'), _('Cashier Code'), _('Job Title'),
        ]
        header_formats = [workbook.add_format(fmt) for fmt in layout['header']]
        first_formats = [workbook.add_format(fmt) for fmt in layout['first']]
        body_formats = [workbook.add_format(fmt) for fmt in layout['body']]
        for col, width in enumerate(layout['widths']):
            sheet.set_column(col, col, width - 0.7109375)
        sheet.set_default_row(layout['row_height'])
        sheet.set_row(0, layout['row_height'])
        for col, title in enumerate(headers):
            sheet.write_string(0, col, title, header_formats[col])
        for index, row in enumerate(sorted(rows, key=lambda r: (r['payment_date'], r['store_id'], r['shift_serial'])), 1):
            formats = first_formats if index == 1 else body_formats
            totals = row['totals']
            for col in range(21):
                sheet.write_blank(index, col, None, formats[col])
            values = {0: row['branch_code'], 1: row['branch_name'], 2: row['shift_serial'],
                      16: row['notes'], 18: row['cashier_name'], 19: row['cashier_code'], 20: row['job_title']}
            for col, value in values.items():
                if col == 2:
                    sheet.write_number(index, col, value, formats[col])
                else:
                    sheet.write_string(index, col, str(value or ''), formats[col])
            for category, col in [('cash', 3), ('visa', 7), ('wallet', 10)]:
                if row['available'][category]:
                    sheet.write_number(index, col, float(totals[category]['expected']), formats[col])
                    sheet.write_number(index, col + 1, float(totals[category]['declared']), formats[col + 1])
                sheet.write_number(index, col + 2, totals[category]['difference'], formats[col + 2])
            sheet.write_blank(index, 13, None, formats[13])
            n = index + 1
            sheet.write_formula(index, 14, f'=SUM(F{n},J{n},M{n},N{n})', formats[14],
                                float(sum(totals[c]['difference'] for c in totals)))
            local_date = fields.Datetime.context_timestamp(self, row['payment_date']).replace(tzinfo=None)
            sheet.write_datetime(index, 17, local_date, formats[17])
        if rows:
            for column in (5, 9, 12, 14):
                for rule in layout['conditional']:
                    sheet.conditional_format(1, column, len(rows), column, {
                        'type': 'cell', 'criteria': rule['operator'], 'value': 0,
                        'format': workbook.add_format(rule['format']),
                    })
            sheet.conditional_format(1, 15, len(rows), 15, {
                'type': 'cell', 'criteria': '<', 'value': 0,
                'format': workbook.add_format({'bg_color': '#D9D9D9'}),
            })
        sheet.set_paper(9)
        sheet.set_portrait()
        sheet.set_margins(0.7, 0.7, 0.75, 0.75)
        sheet.set_header('', {'margin': 0.3})
        sheet.set_footer('', {'margin': 0.3})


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
