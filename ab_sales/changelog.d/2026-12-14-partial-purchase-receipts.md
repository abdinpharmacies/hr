619286e4 | emadco88 | 2026-12-08 | ab_sales/UPD: make sales and purchase receipt queue workers optional

- Queue approvals locally and retry delivery when Central is unavailable.

Current changes before commit:

- Track each release by purchase and revision so Branch can receive more lines from an invoice it has already received in part.
- Keep existing queued approvals retriable and prevent duplicate credits when a confirmation is lost.
- Show the invoice date, batch expiry, selling price per displayed unit and piece totals in the English and Arabic receipt table.

Verified in isolated Odoo 19 databases. Retrying a lost response after later deliveries credited the original lines exactly once. A queued whole-purchase approval also completed successfully.

Files changed:

- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/purchase_receipt_dialog.js
- ab_sales/static/src/pos/purchase_receipt_dialog.xml
- ab_sales/static/src/pos/purchase_receipt_dialog.scss
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-14-partial-purchase-receipts.md
