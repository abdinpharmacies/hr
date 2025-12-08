{
    'name': 'Abdin FingerPrint',
    'version': '19.0.1.0.0',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'depends': ['ab_hr', 'base'],
    'data': [
        'security/ir.model.access.csv',
        'views/ab_hr_fingerprint_device.xml',
        'views/ab_hr_attendance_log.xml',
        'views/ab_hr_attendance_view.xml',
    ],
    'installable': True,
    'application': True,
}
