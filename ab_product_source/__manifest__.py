{
    'version': '19.0.1.0.0',
    'name': 'Abdin Product Source',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'depends': ['base', 'ab_taxes', 'ab_product'],
    'data': [
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/ab_product_source.xml',
        'views/ab_product_inherit.xml',
    ],
}
