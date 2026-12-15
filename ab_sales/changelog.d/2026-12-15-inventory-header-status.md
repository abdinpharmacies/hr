92dec90d | Hossam Elsheikh | 2026-12-14 | ab_sales/ UPD handle successive purchase releases and display receipt lines with prices, dates and quantity totals

- Display prices, dates and quantity totals for each purchase receipt batch.

Files changed:

- ab_sales/changelog.d/2026-12-14-partial-purchase-receipts.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/purchase_receipt_dialog.js
- ab_sales/static/src/pos/purchase_receipt_dialog.scss
- ab_sales/static/src/pos/purchase_receipt_dialog.xml

Current changes before commit:

- Translate the existing Queued, Received and Needs Attention values for purchase receipts in Inventory Headers.

Verified the English and Arabic status labels in Odoo 19 after upgrade.

Files changed:

- ab_sales/changelog.d/2026-12-15-inventory-header-status.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
