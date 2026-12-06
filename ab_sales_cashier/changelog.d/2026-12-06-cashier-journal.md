Current changes before commit:

- Post migration openings, payments and refunds to signed journal lines. Replicate account kinds and cashier permissions.
- Persist blind counts and treasury transfers; aggregate by account, mark included entries only after Central confirmation, and recover retries.
- Keep the original settlement history and expose store-scoped journal entries and lines.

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

726c0ee78 | emadco88 | 2026-12-06 | ab_sales_cashier/ FIX remove native wallet

- Made online handover the default for native cashiers.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-close-wallet-id.md
- ab_sales_cashier/changelog.d/2026-12-06-online-native-drawers.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/models/split_payment.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/views/cashier_close_wizard.xml
- ab_sales_cashier/views/native_inventory.xml
- ab_sales_cashier/views/wallet_handover.xml
