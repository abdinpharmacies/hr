{
    'name': 'Cashier Accounting',
    'version': '19.0.1.1.0',
    'license': 'LGPL-3',
    'category': 'Accounting',
    'author': 'Abdin Pharmacies',
    'developer': 'demo-erp19',
    'depends': ['ab_sales_cashier', 'ab_accounting'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'security/cashier_menu_access.xml',
        'views/treasury_transfer.xml',
    ],
    'installable': True,
}
