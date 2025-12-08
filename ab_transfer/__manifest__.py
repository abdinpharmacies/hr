{
    'name': 'Abdin Transfer',
    'license': 'LGPL-3',
    'application': True,
    'depends': ['base', 'ab_store', 'mail', 'web_domain_field', 'ab_product', 'ab_employee', 'ab_inventory'],
    'category': 'AbdinSupplyChain',
    'data': ['security/ir.model.access.csv',
             'views/transfer_line.xml',
             'views/transfer_header.xml',
             ],

}
