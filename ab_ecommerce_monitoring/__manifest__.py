{
    'name': 'Ecommerce Monitoring',
    'summary': 'Storefront, queue and service monitoring',
    'version': '19.0.1.1.0',
    'category': 'Administration',
    'author': 'Abdin Pharmacies',
    'developer': 'Mohamed Fawzy',
    'license': 'LGPL-3',
    'depends': ['ab_navigation_performance', 'ab_queue_monitor'],
    'data': [
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/monitor.xml',
        'views/monitoring_event.xml',
        'views/dashboard.xml',
    ],
    'assets': {
        'web.assets_frontend': ['ab_ecommerce_monitoring/static/src/browser.js'],
        'ab_ecommerce_monitoring.assets_dashboard': ['ab_ecommerce_monitoring/static/src/dashboard.scss'],
    },
    'installable': True,
    'application': True,
}
