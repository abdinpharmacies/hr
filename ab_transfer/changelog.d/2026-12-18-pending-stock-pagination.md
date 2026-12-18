186ccc85 | Hossam Elsheikh | 2026-12-17 | ab_transfer/improve pending stock window

- Let Branch operators expand receipt cards without losing their stock actions.

Files changed:

- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Display up to 50 inventory lines per page with an exact line count and page count.
- Print every line on the selected card in one document, without changing receipt or rejection actions.
- Leave the Central download, migration script, and shared Inventory screen unchanged.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-18-pending-stock-pagination.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/pending_stock_presentation.js
