{
    'name': 'CRM / OMS Overview',
    'version': '19.0.1.1.0',
    'license': 'LGPL-3',
    'category': 'Sales',
    'author': 'Abdin Pharmacies',
    'developer': 'Alhassan Hossny',
    'depends': ['web', 'ab_crm_sales_workspace', 'ab_crm_website', 'ab_hr'],
    'data': ['views/menus.xml', 'data/channel_health_cron.xml'],
    'assets': {
        'web.assets_backend': ['ab_crm_dashboard/static/src/*'],
        'web.assets_unit_tests': ['ab_crm_dashboard/static/tests/dashboard.test.js'],
    },
    'installable': True,
}
