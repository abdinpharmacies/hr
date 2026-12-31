{
    'name': 'Branch Inventory Reports',
    'version': '19.0.1.3.1',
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
            'ab_inventory_report/static/src/pivot.js',
            'ab_inventory_report/static/src/pivot.xml',
            'ab_inventory_report/static/src/pivot.scss',
        ],
    },
    'installable': True,
}
