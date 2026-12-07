{
    'name': 'Branch Stock Transfers',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': "'emadco88',",
    'application': True,
    'depends': ['ab_sales', 'ab_employee_access_sales', 'ab_hr'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/transfer.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ab_transfer/static/src/pending_stock.js',
            'ab_transfer/static/src/pending_stock.xml',
        ],
    },
    'installable': True,
}
