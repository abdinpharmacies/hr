0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Include the optional cashier screen, native settlement and cash-count reporting in the central development baseline.

Files changed:

- ab_sales_cashier/__init__.py
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-10-07-cashier-status-sync.md
- ab_sales_cashier/changelog.d/2026-10-08-odoo-pending-bills.md
- ab_sales_cashier/changelog.d/2026-10-21-native-collection.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/ab_sales_cashier_close_wizard.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.scss
- ab_sales_cashier/static/src/cashier/cashier_action.xml
- ab_sales_cashier/views/cashier_action.xml
- ab_sales_cashier/views/cashier_close_wizard.xml
- ab_sales_cashier/views/native_inventory.xml

Current changes before commit:

- Apply the central branch-entry check before cashier operations when Central Synchronization is installed.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-03-central-cashier.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
