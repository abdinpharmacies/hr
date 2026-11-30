{
    'name': 'Dynamic Progress Bar',
    'summary': 'Live progress for explicitly instrumented loops',
    'author': 'Grzegorz Marczyński',
    'website': 'https://github.com/gmarczynski/odoo-web-progress',
    'category': 'Productivity',
    'license': 'LGPL-3',
    'version': '19.0.4.1.0',
    'depends': ['web', 'bus'],
    'data': ['security/ir.model.access.csv', 'views/progress_action.xml'],
    'assets': {
        'web.assets_backend': [
            'web_progress/static/src/js/explicit_progress.js',
            'web_progress/static/src/xml/explicit_progress.xml',
            'web_progress/static/src/scss/explicit_progress.scss',
        ],
    },
    'installable': True,
    'auto_install': False,
}
