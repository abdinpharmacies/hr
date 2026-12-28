{
    'name': 'Inventory Management',
    'version': '19.0.1.2.0',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': "'hossam elsheikh',",
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['ab_transfer', 'ab_inventory', 'ab_product_source', 'ab_sales', 'mail'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/correction.xml',
    ],
    'assets': {'web.assets_backend': [
        'ab_inventory_management/static/src/correction_form.js',
        'ab_inventory_management/static/src/correction_form.xml',
    ]},
    'installable': True,
}
