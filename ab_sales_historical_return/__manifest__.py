{
    'name': 'Historical Sales Return',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': "'emadco88',",
    'depends': ['ab_sales', 'ab_sales_cashier'],
    'auto_install': False,
    'assets': {
        'web.assets_backend': [
            'ab_sales_historical_return/static/src/historical_return.xml',
        ],
    },
    'installable': True,
}
