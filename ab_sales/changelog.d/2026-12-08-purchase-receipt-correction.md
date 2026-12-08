576e09e8 | Hossam Elsheikh | 2026-12-08 | ab_sales/FEAT: send receipt rejections to Central and retain the approving employee

Current changes before commit:

- Confirm a committed purchase receipt immediately and keep the existing cron fallback when the optional queue addon is not installed.
- Give the optional queue addon scheduling entry points for stock and purchase delivery without adding a Queue Job dependency to Sales.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-purchase-receipt-correction.md
- ab_sales/models/local_stock.py
- ab_sales/models/offline_sales.py
- ab_sales/models/purchase_receipt.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/purchase_receipt_dialog.js
