# -*- coding: utf-8 -*-
{
    'name': "Abdin hr",

    'summary': """Abdin HR - employees and jobs data""",

    'description': """
        Long description of module's purpose
    """,
    'license': 'LGPL-3',

    'author': "My Company",
    'website': "http://www.yourcompany.com",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/13.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Abdin',
    'version': '19.0.1.0.0',
    # any module necessary for this one to work correctly
    'depends': ['base', 'mail', 'abdin_et', 'mail', 'ab_costcenter',
                'ab_store'],

    # always loaded
    'data': [
        'security/security_groups.xml',
        'security/record_rules.xml',
        'security/ir.model.access.csv',
        'views/00_menus.xml',
        'views/ab_hr_job_occupied.xml',
        'views/history.xml',
        'views/ab_hr_job.xml',
        'views/history_report.xml',
        'views/hris.xml',
        'views/history_action_type.xml',
        'report/templates/xlsx_salaries.xml',
        'report/templates/template_salaries.xml',
        'report/templates/pdf_salaries.xml',
        'report/templates/template_salaries_compare.xml',
        'report/templates/pdf_salaries_compare.xml',
        'report/report_xlsx.xml',
        'views/manpower.xml',
        'views/ab_hr_employee.xml',
        'views/ab_hr_department.xml',
        'static/templates/template_termination_feedback.xml',
        'static/templates/xlsx_termination_feedback.xml',
        'data/data.xml',
    ],
    "application": True,
    "installable": True,
    "auto_install": True,

    'web.assets_backend': [
        'ab_hr/static/src/scss/hr.scss',
        'ab_hr/static/src/js/chat_mixin.js',
        'ab_hr/static/src/js/hr_employee.js',
        'ab_hr/static/src/js/language.js',
        'ab_hr/static/src/js/m2x_avatar_employee.js',
        'ab_hr/static/src/js/standalone_m2o_avatar_employee.js',
        'ab_hr/static/src/js/user_menu.js',
        'ab_hr/static/src/models/*/*.js',
    ],
    'web.assets_qweb': [
        'ab_hr/static/src/xml/hr_templates.xml',
    ],

}
