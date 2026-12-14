2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

- Show pending stock for the active POS session and its matching draft.

Current changes before commit:

- Display each released purchase in a table and keep its confirmation and rejection reason beside that receipt.
- Apply Receive and Reject to all lines released together by Central. Branch staff cannot select lines.

Verified in the English and Arabic Odoo 19 popup on desktop and narrow screens with simulated stock responses.

Files changed:

- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/changelog.d/2026-12-14-purchase-receipt-table.md
