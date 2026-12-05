Current changes before commit:

- Document that an unassigned Central wallet is global, while Branch keeps explicit store permissions from each catalog download.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-05-global-wallets.md

a9c18fbe4 | emadco88 | 2026-12-05 | ab_sales_cashier/ UPD new strucure

- Added split payments and online drawer handovers.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-wallet-handover.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/views/wallet_handover.xml
