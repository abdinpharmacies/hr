Current changes before commit:

- Send Branch sales, returns, and inventory movements through Central's shared sync endpoint.
- Preserve existing operation identities, stock guards, and acknowledgment checks.

Files changed:

- ab_sales/changelog.d/2026-12-19-branch-sync-v2.md
- ab_sales/models/record_sync.py
- ab_sales/models/stock_ledger.py
