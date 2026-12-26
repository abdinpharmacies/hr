## 7f715c6a5 — demo-erp19 — 2026-12-26

ab_sales: grant Sales Managers read-only browsing

- Allow Sales Managers to browse received sales and returns.

## Current changes before commit:

- Use the active batch revision for current stock views and preserve the original movement revision when validating Branch delivery.

Files changed: `models/receiver.py`, `models/record_sync.py`, `changelog.d/2026-12-26-batch-recount.md`.
