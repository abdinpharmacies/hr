{
    "name": "Abdin Sales Cashier",
    "version": "19.0.6.2.0",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "depends": ["ab_sales", "ab_hr", "ab_odoo_replication"],
    "data": [
        "security/record_rules.xml",
        "security/ir.model.access.csv",
        "views/cashier_action.xml",
        "views/wallet_handover.xml",
        "views/journal.xml",
        "views/cashier_receipt.xml",
        "report/handover_receipt.xml",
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
