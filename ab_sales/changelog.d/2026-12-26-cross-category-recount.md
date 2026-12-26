## 6edf16a26 — emadco88 — 2026-12-26

Receive versioned batch recount corrections at Branch

- Use revised conversions for new sales and the original conversion for historical returns.

Files changed: `models/ab_sales_return_ui_api.py`, `models/record_sync.py`,
`models/stock_ledger.py`, `i18n/ar.po`, `i18n/ar_001.po`,
`changelog.d/2026-12-26-batch-recount.md`.

## Current changes before commit:

- Allocate cross-category stock and returns only as whole original sales packages; never sell it as loose old units.
- Keep a sale line from mixing revisions of the same batch during stock reconciliation.

Files changed: `models/stock_ledger.py`, `changelog.d/2026-12-26-cross-category-recount.md`.
