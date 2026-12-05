{
    "name": "Ab Sales HR",
    "version": "19.0.1.1.2",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "summary": "Employee sales roles and job mappings.",
    "depends": [
        "web",
        "ab_widgets",
        "ab_sales",
        "ab_employee_access",
        "ab_hr",
    ],
    "data": [
        "security/security_groups.xml",
        "security/ir.model.access.csv",
        "views/pos_return_permissions.xml",
        "views/ab_employee_access_sales_job_role_mapping_views.xml",
    ],
    "installable": True,
    "application": False,
}
