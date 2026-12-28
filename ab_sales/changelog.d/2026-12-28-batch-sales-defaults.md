Reference commit: `60aaeac8` — emadco88 — 2026-12-28
Subject: feat(ab_sales): implement batch-aware POS selling and stock distribution

Current changes before commit:

- Import Central’s batch selling unit and category and use the batch defaults when the product’s defaults have changed.
- Accept differences up to EGP 1 per recorded purchase unit for an already used batch, retaining the Branch cost and all other receipt checks.

- Submit and display verified batch-backed sales when product defaults are missing, without changing the batch price or return basis.

Files changed:

- `ab_sales/changelog.d/2026-12-28-batch-sales-defaults.md`
- `ab_sales/models/receipt_batches.py`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/models/ab_sales_pos_api.py`
