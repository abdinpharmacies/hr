{
    'name': 'Inventory Management',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': "'hossam elsheikh',",
    'category': 'AbdinSupplyChain',
    'depends': ['ab_transfer', 'ab_sales', 'ab_inventory'],
    'data': ['security/ir.model.access.csv'],
    'assets': {'web.assets_backend': [
        'ab_inventory_management/static/src/batch_holds.js',
        'ab_inventory_management/static/src/batch_holds.xml',
    ]},
    'installable': True,
}
