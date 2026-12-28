## 36d8655a — hager yasser — 2026-12-28

feat(ab_sales): add invoice and return pivots, filters and audit fields

- Add pivot views and filters for received invoices and returns.

Files changed: `__manifest__.py`, `changelog.d/2026-12-28-received-document-reporting.md`, `i18n/ar.po`, `i18n/ar_001.po`, `views/sales_receiver.xml`.

## Current changes before commit:

- Sum stock in selling packages using each store’s confirmed batch conversion.
- Validate reported units and factors against the recorded batch revision.

Files changed: `models/receiver.py`, `models/record_sync.py`, `changelog.d/2026-12-28-batch-packaging.md`.
