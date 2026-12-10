# -*- coding: utf-8 -*-
{
    'name': "ab_store",
    'license': 'LGPL-3',
    'summary': """
        Short (1 phrase/line) summary of the module's purpose, used as
        subtitle on modules listing or apps.openerp.com""",

    'description': """
        Long description of module's purpose
    """,

    'author': "My Company",
    'website': "http://www.yourcompany.com",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'AbdinSupplyChain',
    'version': '19.0.1.3.0',

    # any module necessary for this one to work correctly
    'depends': ['base'],

    # always loaded
    'data': [
        'security/security_group.xml',
        'security/replica_access_groups.xml',
        'security/ir.model.access.csv',
        'data/ab_replica_db_sequence.xml',
        'views/store.xml',
        'views/ab_replica_db.xml',
        'views/replica_user_access_views.xml',
        'views/ab_store_ip.xml',
        # 'views/city_inherit.xml',

    ],
    'assets': {
        'web.assets_backend': [
            'ab_store/static/src/js/replica_password_field.js',
            'ab_store/static/src/xml/replica_password_field.xml',
            'ab_store/static/src/scss/replica_password_field.scss',
        ],
    },
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    'installable': True,
}
