{
    'name': 'Abdin Sales',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['base', 'ab_customer', 'ab_product', 'ab_store', 'ab_eplus_connect',
                'abdin_et'],
    'data': [
        'security/groups_sales.xml',
        # 'security/rules_sales.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/sales_header.xml',
        'views/ab_sales_configuration.xml',
        'views/ab_product_inherit.xml',
    ],
    'assets': {
        'web.assets_backend': [
        ],
    },

    'installable': True,
}
