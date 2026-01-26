{
    'name': 'Abdin Widgets',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'Abdin',
    'application': False,
    'depends': ['web'],
    'assets': {
        'web.assets_backend': [
            'ab_widgets/static/src/ab_many2one.js',
            'ab_widgets/static/src/ab_many2one.xml',
            'ab_widgets/static/src/ab_many2one.scss',
        ],
    },
    'installable': True,
}
