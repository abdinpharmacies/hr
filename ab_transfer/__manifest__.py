{
    'name': 'Branch Stock Transfers',
    'version': '19.0.1.0.12',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': "'emadco88',",
    'application': True,
    'depends': ['ab_sales', 'ab_employee_access_sales', 'ab_hr', 'ab_widgets'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/transfer.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ab_transfer/static/src/transfer_dashboard.js',
            'ab_transfer/static/src/transfer_dashboard.xml',
            'ab_transfer/static/src/transfer_dashboard.scss',
            'ab_transfer/static/src/pending_stock.js',
            'ab_transfer/static/src/pending_stock.xml',
            'ab_transfer/static/src/transfer_window.js',
            'ab_transfer/static/src/transfer_window.xml',
            'ab_transfer/static/src/transfer_window.scss',
        ],
    },
    'installable': True,
}
