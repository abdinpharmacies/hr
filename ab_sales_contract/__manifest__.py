{
    'name': 'Abdin Sales Contract',
    'application': True,
    'depends': ['ab_sales'],

    'data': [
        'security/ir.model.access.csv',
        'views/ab_sales_contract_views.xml',
        'views/ab_customer_inherit.xml',
    ]


}
