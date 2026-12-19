{
    'name': 'Cashier Accounting',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'Accounting',
    'author': 'Abdin Pharmacies',
    'developer': 'demo-erp19',
    'depends': ['ab_sales_cashier', 'ab_accounting'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/treasury_transfer.xml',
    ],
    'installable': True,
}
