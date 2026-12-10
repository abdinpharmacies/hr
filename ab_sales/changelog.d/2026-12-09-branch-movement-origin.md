551d5911 | Hossam Elsheikh | 2026-12-09 | ab_sales: improve POS shortage reconciliation and hide External Reference by default

Current changes before commit:

- Send the full submitted bill and its lines independently of saved movements. Preserve original posting facts in business fields without a delivery payload column.
- Track document and saved movement delivery with the same sync states. Keep shortages independent; disallow cancelling a submitted bill.
- Provide the administrator-only Sync Pending Records action, with a direct fallback and delivery totals.
- Fix POS submission and stock refresh for products with or without stock, and show a readable submit error instead of crashing the notification.

Files changed:

- ab_sales/STOCK_LEDGER.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-09-branch-movement-origin.md
- ab_sales/data/offline_sales.xml
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/local_stock.py
- ab_sales/models/offline_inventory.py
- ab_sales/models/offline_sales.py
- ab_sales/models/record_sync.py
- ab_sales/models/shortage_reconciliation.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/shortage_reconciliation.js
- ab_sales/static/src/pos/shortage_reconciliation.xml
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/views/ab_replica_db_inherit.xml
- ab_sales/views/sales_header.xml
- ab_sales/views/stock_ledger.xml
