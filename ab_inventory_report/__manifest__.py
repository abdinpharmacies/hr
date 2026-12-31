{
    'name': 'Branch Inventory Reports',
    'version': '19.0.1.1.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': 'hossam elsheikh',
    'application': True,
    'depends': ['ab_inventory'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ab_inventory_report/static/src/batches.js',
            'ab_inventory_report/static/src/batches.xml',
        ],
    },
    'installable': True,
}
