{
    'name': 'Cashier Accounting',
    'version': '19.0.2.2.1',
    'license': 'LGPL-3',
    'category': 'Accounting',
    'author': 'Abdin Pharmacies',
    'developer': 'demo-erp19',
    'depends': ['ab_sales_cashier', 'ab_accounting', 'ab_hr', 'report_xlsx'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'security/cashier_menu_access.xml',
        'views/treasury_transfer.xml',
        'views/shift_report.xml',
        'views/live_report.xml',
        'report/shift_close_xlsx.xml',
    ],
    'assets': {
        'web.assets_backend': ['ab_accounting_cashier/static/src/custom_period.js'],
    },
    'installable': True,
    'application': True,
}
