{
    "name": "Ab Purchase Order",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "application": True,
    "depends": [
        "base",
        "mail",
        "ab_product",
        "ab_store",
        "ab_sales",
    ],
    "data": [
        "security/security_groups.xml",
        "security/ir.model.access.csv",
        "security/record_rules.xml",
        "data/ab_purchase_order_sequence.xml",
        "views/menus.xml",
        "views/ab_purchase_order_action.xml",
        "views/ab_purchase_order_views.xml",
        "wizard/ab_purchase_order_line_import_wizard_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ab_purchase_order/static/src/planner/**/*.js",
            "ab_purchase_order/static/src/planner/**/*.xml",
            "ab_purchase_order/static/src/planner/**/*.scss",
        ],
    },
    "installable": True,
}
