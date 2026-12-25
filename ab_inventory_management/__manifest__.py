{
    'name': 'Inventory Management',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': "'hossam elsheikh',",
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['ab_transfer', 'ab_inventory', 'ab_product_source', 'ab_sales', 'ab_hr'],
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/correction.xml',
    ],
    'installable': True,
}
