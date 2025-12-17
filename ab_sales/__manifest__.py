{
    'name': 'Abdin Sales',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['base', 'ab_customer', 'ab_product', 'ab_store', 'ab_eplus_connect',
                'abdin_et'],
    'data': [
        'data/ir_cron.xml',
        'security/groups_sales.xml',
        # 'security/rules_sales.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/ab_sales_return.xml',
        'views/sales_header.xml',
        'views/ab_sales_configuration.xml',
        'views/ab_sales_inventory.xml',
        'views/ab_product_inherit.xml',
        'views/ab_product_balance_wizard.xml',
        'views/product_store_balance_qweb.xml',
        'views/ab_sales_unavailable_wizard.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ab_sales/static/src/js/many2one_search_more_f1.js',
            'ab_sales/static/src/add_products/**/*.js',
            'ab_sales/static/src/add_products/**/*.xml',
            'ab_sales/static/src/add_products/**/*.scss',
        ],
    },

    'installable': True,
}
