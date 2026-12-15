92dec90d | Hossam Elsheikh | 2026-12-14 | ab_sales/ UPD handle successive purchase releases and display receipt lines with prices, dates and quantity totals

- Supports successive releases and shows purchase receipt detail.

Files changed:

- ab_sales/changelog.d/2026-12-14-partial-purchase-receipts.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/purchase_receipt_dialog.js
- ab_sales/static/src/pos/purchase_receipt_dialog.scss
- ab_sales/static/src/pos/purchase_receipt_dialog.xml

Current changes before commit:

- Retain the business invoice number in purchase receipts so Branch can find the original receipt by invoice number when returning stock.

Files changed:

- ab_sales/changelog.d/2026-12-15-receipt-return-invoice-number.md
- ab_sales/models/stock_ledger.py
