{
    "name": "Abdin Sales Cashier",
    "version": "19.0.3.0.2",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "depends": ["ab_sales_inventory", "ab_hr", "ab_odoo_replication"],
    "data": [
        "security/record_rules.xml",
        "security/ir.model.access.csv",
        "views/cashier_action.xml",
        "views/cashier_close_wizard.xml",
        "views/native_inventory.xml",
        "views/wallet_handover.xml",
        "views/journal.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ab_sales_cashier/static/src/cashier/**/*.js",
            "ab_sales_cashier/static/src/cashier/**/*.xml",
            "ab_sales_cashier/static/src/cashier/**/*.scss",
        ],
    },
    "installable": True,
}
