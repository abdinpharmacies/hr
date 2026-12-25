## Recent relevant commit

- Commit: `840f75ad`
- Author: emadco88
- Date: 2026-12-25
- Original subject: ab_sales: sync stores and receipt masters by record ID
- Identified Branch stores and shared receipt masters by ID.

Files changed: `models/receipt_batches.py`, `models/record_sync.py`, `models/stock_ledger.py`, `changelog.d/2026-12-25-shared-master-ids.md`.

## Current changes before commit:

- Send only approved optional invoice and return fields, skipping fields unavailable on the Branch while keeping transactional values unchanged.

Files changed: `__manifest__.py`, `models/__init__.py`, `models/reporting_fields.py`, `models/record_sync.py`, `changelog.d/2026-12-25-branch-reporting-payload.md`.
