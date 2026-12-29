{
    'name': 'Inventory Management',
    'version': '19.0.1.2.1',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': "'hossam elsheikh',",
    'category': 'AbdinSupplyChain',
    'depends': ['ab_transfer', 'ab_sales', 'ab_inventory', 'mail'],
    'data': ['security/ir.model.access.csv', 'data/batch_price_sync.xml'],
    'assets': {'web.assets_backend': [
        'ab_inventory_management/static/src/batch_holds.js',
        'ab_inventory_management/static/src/batch_holds.xml',
        'ab_inventory_management/static/src/correction_requests.js',
        'ab_inventory_management/static/src/correction_requests.xml',
    ]},
    'installable': True,
}
