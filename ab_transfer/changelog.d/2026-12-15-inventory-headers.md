09ba7d39 | Hossam Elsheikh | 2026-12-14 | ab_transfer/ UPD redesign pending purchase receipt popup and retain full-release approval and rejection

- Show released purchase lines together and keep each receipt decision on the full batch.

Files changed:

- ab_transfer/changelog.d/2026-12-14-purchase-receipt-table.md
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Add Inventory Headers under Sales → Reports for internal users. Show the newest headers first with the creation date, store, transfer destination, purchase receipt status and reference.
- Keep the list read-only and preserve the existing store rules and Pending Inventory screen.

Verified the menu, column order, assigned transfers and denied create, edit and delete operations in an isolated Odoo 19 database.

Files changed:

- ab_transfer/changelog.d/2026-12-15-inventory-headers.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/views/transfer.xml
