{
    "name": 'HR Effects',
    'summary': """Effects Data like""",
    'license': 'LGPL-3',
    'category': 'Abdin',
    'version': '0.1',
    'depends': ['ab_hr', 'base', 'mail', 'abdin_et', 'mail', 'abdin_telegram', 'ab_costcenter', 'ab_store'],

    'data': [
        'data/ab_hr_effect_type.xml',
        'security/record_rules_hr_basic_effect.xml',
        'security/record_rules_hr_effect.xml',
        'security/record_rules_hr_effect_wizard.xml',
        'security/ir.model.access.csv',
        'views/menus.xml',
        'views/ab_hr_employee_inherit.xml',
        'views/ab_hr_effect_type.xml',
        'views/ab_hr_effect.xml',
        'views/ab_hr_basic_effect.xml',
        'views/ab_hr_effect_wizard.xml'
    ],
    "application": True,
    "installable": True,
    "auto_install": True,

}
