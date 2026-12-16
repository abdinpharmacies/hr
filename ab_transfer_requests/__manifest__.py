{
    'name': 'Branch Transfer Requests',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': "'hossam elsheikh',",
    'depends': ['ab_transfer'],
    'assets': {'web.assets_backend': [
        'ab_transfer_requests/static/src/requests.js',
        'ab_transfer_requests/static/src/requests.xml',
        'ab_transfer_requests/static/src/requests.scss',
    ]},
    'installable': True,
}
