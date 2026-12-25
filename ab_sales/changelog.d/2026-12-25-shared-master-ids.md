## Recent relevant commit

- Commit: `a7370436`
- Author: hager yasser
- Date: 2026-12-22
- Original subject: ab_sales/FEAT: select stock groups by price and expiry in POS
- POS retains posted stock group evidence for document delivery.

Files changed:

- ab_sales/models/record_sync.py

## Current changes before commit:

- Send the shared store ID for sale, return, and inventory delivery.
- Resolve receipt products, units, and taxes by their exact shared IDs, without a name or code fallback.

Files changed:

- ab_sales/models/record_sync.py
- ab_sales/models/receipt_batches.py
- ab_sales/models/stock_ledger.py
- ab_sales/changelog.d/2026-12-25-shared-master-ids.md
