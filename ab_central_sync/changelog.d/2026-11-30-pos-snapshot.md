0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Introduced central synchronization and the branch stock snapshot.

Current changes before commit:

- Serve stock snapshot pages from a repeatable-read transaction and batch product and package lookups using the existing quantity, price and expiry rules.

- Return a short authenticated confirmation when the staged store’s quantities, valuation inputs, expiry cutoff and acknowledgments match the published snapshot.

Files changed:

- ab_central_sync/controllers/main.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-11-30-pos-snapshot.md
