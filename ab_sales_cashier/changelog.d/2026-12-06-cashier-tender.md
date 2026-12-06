Current changes before commit:

- Show tender, signed remaining amount and cash change while allocating sales or refunds. Record only cash retained, and require exact refunds.
- Focus and select the cash amount on opening, navigate between accounts with Tab or arrow keys, and separate balances from tender in Arabic and English.

Files changed:
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-cashier-tender.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/tender.scss

f76998dc4 | emadco88 | 2026-12-06 | ab_sales_cashier/ UPD je like system

- Introduced cashier journal settlement and permanent blind handovers.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-cashier-journal.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet_replication.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/views/wallet_handover.xml
