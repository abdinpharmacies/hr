{
    'name': 'Central Synchronization',
    'description': 'Branch-scoped inventory synchronization and shared model API.',
    'version': '19.0.9.4.2',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': 'hossam elsheikh',
    'category': 'Inventory',
    'depends': ['ab_inventory'],
    'data': [
        'security/security_groups.xml',
        'security/gateway_user.xml',
        'security/ir.model.access.csv',
        'data/gateway_policies.xml',
        'views/gateway.xml',
        'views/enrollment.xml',
    ],
    'installable': True,
}
