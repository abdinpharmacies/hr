{
    "name": "Abdin Cashier Treasury",
    "version": "19.0.3.0.0",
    "license": "LGPL-3",
    "category": "AbdinSupplyChain",
    "author": "Abdin Pharmacies",
    "depends": ["ab_sales", "ab_hr", "ab_central_sync"],
    "data": [
        "security/handover_groups.xml",
        "security/record_rules.xml",
        "security/ir.model.access.csv",
        "views/wallet_handover.xml",
        "views/journal.xml",
    ],
    "installable": True,
}
