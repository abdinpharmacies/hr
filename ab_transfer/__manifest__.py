{
    'name': 'Branch Transfer Receiver',
    'version': '19.0.1.0.7',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': "'demo-erp19',",
    'application': True,
    'depends': ['ab_inventory', 'ab_sales'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/transfer.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ab_transfer/static/src/stock_move_reason.js',
            'ab_transfer/static/src/reservation_balances.js',
            'ab_transfer/static/src/reservation_balances.xml',
        ],
    },
    'installable': True,
}
