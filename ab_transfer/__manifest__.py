{
    'name': 'Abdin Transfer',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'application': True,
    'depends': ['base', 'ab_store', 'mail', 'web_domain_field', 'ab_product', 'ab_hr', 'ab_inventory', 'ab_eplus_connect'],
    'category': 'AbdinSupplyChain',
    'data': ['security/ir.model.access.csv',
             'views/ab_transfer_line.xml',
             'views/ab_transfer_header.xml',
             ],

    'installable': True,
}
