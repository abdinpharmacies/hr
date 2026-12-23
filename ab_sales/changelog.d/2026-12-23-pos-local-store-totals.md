0b4d19f8 | Hossam Elsheikh | 2026-12-16 | ab_sales: Show all-branch stock and localize the balance dialog

- Added the Central all-branch balance to POS search cards and to the stock-by-store dialog.

Files changed:

- ab_sales/models/store_totals.py
- ab_sales/static/src/pos/pos_action.js

Current changes before commit:

- POS search cards display locally stored balances from visible sales stores without calling Central. Missing balances are shown as unknown, not zero.
- The stock-by-store button still fetches live Central stock for the selected product, without changing checkout stock validation.

Files changed:

- ab_sales/changelog.d/2026-12-23-pos-local-store-totals.md
- ab_sales/models/store_totals.py
- ab_sales/static/src/pos/pos_action.js
