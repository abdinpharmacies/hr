c6ac251ee | emadco88 | 2026-12-05 | ab_sales/ FEAT Cache branch inventory and queue offline sales reports on invoice headers

Current changes before commit:

- Keep catalog and balance displays usable when Central rejects a request. Do not expose cached stock after a denial.
- Show a warning when the POS retains a draft pending stock confirmation.

Files changed:

- ab_sales/models/offline_inventory.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/views/product_store_balance_qweb.xml
- ab_sales/changelog.d/2026-12-05-pos-stock-lookup.md
