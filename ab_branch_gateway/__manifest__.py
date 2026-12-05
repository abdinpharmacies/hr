{
    'name': 'Branch Model Gateway',
    'version': '19.0.3.1.1',
    'license': 'LGPL-3',
    'author': 'Abdin Pharmacies',
    'developer': 'hagerYasser',
    'depends': ['ab_sales_inventory', 'ab_accounting', 'ab_sales_doctor', 'ab_hr', 'ab_odoo_connect', 'ab_odoo_replication'],
    'data': ['security/security.xml', 'security/ir.model.access.csv', 'views/gateway.xml'],
    'assets': {'web.assets_backend': ['ab_branch_gateway/static/src/central_master.js']},
    'installable': True,
    'application': False,
}
