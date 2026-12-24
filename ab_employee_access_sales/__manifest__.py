{
    "name": "Employee Sales Access",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "author": "Abdin Pharmacies",
    "developer": "demo-erp19",
    "depends": ["ab_employee_access", "ab_hr", "ab_sales"],
    "data": [
        "security/ir.model.access.csv",
        "views/ab_employee_access_sales_job_role_mapping_views.xml",
        "views/menus.xml",
        "data/employee_sales_access_cron.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
