"""Export the complete branch comparison as a single values-only worksheet."""
from io import BytesIO

import xlsxwriter


def inventory_workbook(headers, branches, rows, unavailable, rtl):
    stream = BytesIO()
    options = {'constant_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False}
    with xlsxwriter.Workbook(stream, options) as book:
        sheet = book.add_worksheet('Inventory')
        if rtl:
            sheet.right_to_left()
        heading = book.add_format({'bg_color': '#15585B', 'font_color': '#FFFFFF', 'bold': True})
        number = book.add_format({'num_format': '0.00'})
        sheet.freeze_panes(1, 3)
        sheet.set_column(0, 0, 48)
        sheet.set_column(1, 2, 24)
        columns = {branch['id']: pos for pos, branch in enumerate(branches, 3)}
        if columns:
            sheet.set_column(3, len(columns) + 2, 22)
        sheet.write_row(0, 0, headers + [branch['name'] for branch in branches], heading)
        for index, row in enumerate(rows, 1):
            sheet.write_row(index, 0, [row['product'], row['status'], row['unit']])
            for store_id, quantity in row['values'].items():
                if quantity is None:
                    sheet.write_string(index, columns[store_id], unavailable)
                else:
                    sheet.write_number(index, columns[store_id], quantity, number)
    return stream.getvalue()
