Reference commit: `b30d250e` — demo-erp19 — 2026-12-28
Subject: feat(ab_sales): support batch-aware stock conversion and sales synchronization

Current changes before commit:

- Publish verified batch selling defaults with receipt metadata and use the batch selling unit for stock quantities.

Files changed:

- `ab_sales/changelog.d/2026-12-28-batch-sales-defaults.md`
- `ab_sales/models/receipt_batches.py`
- `ab_sales/models/receiver.py`
