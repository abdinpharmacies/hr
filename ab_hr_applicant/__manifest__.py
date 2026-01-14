# -*- coding: utf-8 -*-
{
    'name': "Abdin HR Applicant",
    'license': 'LGPL-3',
    'author': "Abdin Pharmacies",
    'category': 'Abdin',
    'version': '0.1',
    'depends': ['base', 'ab_hr', 'ab_cities', 'website', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        # 'views/ab_hr_application.xml',
        'views/ab_hr_application_report.xml',
        'views/website_application_templates.xml',
        'views/ab_hr_interviews.xml',
        'views/ab_hr_interviews_action.xml',

    ],
    'assets': {'web.assets_frontend': ['ab_hr_applicant/static/src/js/application_form.js']},
}
