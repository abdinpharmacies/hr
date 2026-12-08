from odoo.tools.sql import rename_column


def migrate(cr, version):
    rename_column(cr, 'ab_sales_header', 'source_document', 'res_id')
    rename_column(cr, 'ab_sales_line', 'source_line', 'res_id')
