## Recent relevant commit

- Commit: `94edb028`
- Author: emadco88
- Date: 2026-12-24
- Original subject: Move Central stock revisions off store records
- Central continues to serialize Branch stock operations using the store revision.

Files changed:

- ab_sales/models/record_sync.py

## Current changes before commit:

- Authorize sales, returns, and inventory delivery by shared store ID without changing existing receipt hashes.
- Include shared product, unit, and tax IDs in released receipt batch snapshots.

Files changed:

- ab_sales/SYNC.md
- ab_sales/models/record_sync.py
- ab_sales/models/receipt_batches.py
- ab_sales/changelog.d/2026-12-25-shared-master-ids.md
