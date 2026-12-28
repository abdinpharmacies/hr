Reference commit: `b8710af04` — emadco88 — 2026-12-10
Subject: Keep Branch sales return drafts in the browser

Current changes before commit:

- Show the server-calculated refund for promotional returns in the draft and use the same calculation when posting to the cashier.
- Account for previous returns by original sale line and retain the posted refund as the official return total.

Files changed:

- ab_sales/models/ab_sales_return_router.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/changelog.d/2026-12-28-promotion-return-repricing.md
