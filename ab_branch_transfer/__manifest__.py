{
    'name': 'Branch Transfers',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'author': 'Abdin Pharmacies',
    'developer': 'emadco88',
    'depends': ['ab_sales', 'ab_employee_access_sales', 'ab_hr'],
    'assets': {
        'web.assets_backend': [
            'ab_branch_transfer/static/src/transfers.js',
            'ab_branch_transfer/static/src/transfers.xml',
        ],
    },
    'installable': True,
}
