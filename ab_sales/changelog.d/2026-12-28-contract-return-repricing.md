Reference commit: `5d0cca37b` — emad-abdin-57 — 2026-12-28
Subject: ab_sales_promo/ FIX return

Current changes before commit:

- Display the verified server-side contract refund in the draft and use the same calculation when posting a Branch stock return.
- Continue to cap the refund at the customer's remaining paid amount after previous returns.

Files changed:

- ab_sales/changelog.d/2026-12-28-contract-return-repricing.md
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
