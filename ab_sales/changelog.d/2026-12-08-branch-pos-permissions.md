619286e4 | emadco88 | 2026-12-08 | ab_sales/UPD: make sales and purchase receipt queue workers optional

Current changes before commit:

- Authorize Branch POS submission and retry using the current employee PIN session without granting inventory write access.
- Add Bills Awaiting Stock to the POS. Only the bill store’s saved, available stock is used, and only when Branch owns that store’s stock.
- Validate the original bill and reserve only the outstanding quantity; preserve its sale and payment identity for queued delivery.
- Show “Bill submitted to cashier” instead of the Central payment-confirmation warning for the ordinary queued POS sale.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-branch-pos-permissions.md
- ab_sales/doc/branch_pos_shortage.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/shortage_reconciliation.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/static/src/pos/shortage_reconciliation.js
- ab_sales/static/src/pos/shortage_reconciliation.xml
- ab_sales/views/stock_ledger.xml

Live verification: internal account `2449`, without Sales Stock Operator or
legacy Cashier access, submitted Branch bill `217105`, line `542562`, for
three boxes of product `C`. In store `1`, batch `2820280` moved from 499 to
496 pieces. Central accepted sale and payment status as receipts `86` and
`87`, with stock movement `77` only. The old bill-form
action denied a call without POS authorization. Store `1` is Central-managed,
so no new shortage or purchase was created for the live test.
