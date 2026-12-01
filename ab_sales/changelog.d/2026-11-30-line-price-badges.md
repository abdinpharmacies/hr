ebacefdf | emadco88 | 2026-10-27 | ab_sales/ FIX show price tags

- Added price and quantity badges to invoice-line refreshes.

Current changes before commit:

- Load prices on the newly inserted POS line and request batch details on line refresh.
- Keep a cashier's selected price when a pending details request completes and ignore responses from a previous store.

Files changed:

- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_balance_refresh.js
- ab_sales/changelog.d/2026-11-30-line-price-badges.md
