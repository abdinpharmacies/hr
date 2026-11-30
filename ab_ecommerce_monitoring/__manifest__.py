{
    'name': 'Ecommerce Monitoring',
    'summary': 'Storefront, queue and service monitoring',
    'version': '19.0.1.0.0',
    'category': 'Administration',
    'author': 'Abdin Pharmacies',
    'developer': 'Mohamed Fawzy',
    'license': 'LGPL-3',
    'depends': ['ab_navigation_performance', 'ab_queue_monitor'],
    'data': ['views/monitor.xml'],
    'assets': {'web.assets_frontend': ['ab_ecommerce_monitoring/static/src/browser.js']},
    'installable': True,
    'application': True,
}
