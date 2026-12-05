Current changes before commit:

- Show only accessible pending returns linked to a native sale in a native store's cashier queue. Apply the same store and origin checks when opening a return, and filter before the list limit.
- Verified native and legacy queues, detail lookup, and unauthorized access on a fresh local cashier installation.

Files changed:

- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/changelog.d/2026-12-05-native-return-queue.md

0b0fc6f36 | Alhassan Hossny | 2026-10-28 | ab_sales_cashier/feat: settle native invoices without duplicate stock movements

- Added native cashier settlement and cash-count access controls.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-10-21-native-collection.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml
- ab_sales_cashier/views/native_inventory.xml
