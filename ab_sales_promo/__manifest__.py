{
    'name': 'Abdin Sales',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['base', 'ab_customer', 'ab_product', 'ab_store', 'ab_promo_program', 'ab_eplus_connect',
                'abdin_et'],
    'data': [
        'security/groups_sales.xml',
        # 'security/rules_sales.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/ab_product_balance_wizard.xml',
        'views/sales_header.xml',
        'views/sales_line.xml',
        'views/ab_sales_unavailable_wizard.xml',
        'views/ab_sales_eplus_configuration.xml',
        'views/ab_product_inherit.xml',
        'views/ab_sales_eplus_return.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # 'ab_sales_eplus/static/src/js/datalist_widget.js',
            # 'ab_sales_eplus/static/src/js/ab_sales_renderer_list.js',
            # 'ab_sales_eplus/static/src/js/many2one_search_more_f1.js',
        ],
    },

    'installable': True,
}
