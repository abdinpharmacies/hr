60aaeac8 | emadco88 | 2026-12-28 | feat(ab_sales): implement batch-aware POS selling and stock distribution

- Added verified batch selling units to POS price groups and stock allocation.

Files changed:
- `ab_sales/models/stock_ledger.py`

Current changes before commit:

- Offer a legacy batch’s recorded stock unit when its selling unit is missing and the catalog unit is incompatible with the batch. POS shows the verified package and validates its stock group without changing the catalog or receipts.

Files changed:
- `ab_sales/models/stock_ledger.py`
- `ab_sales/changelog.d/2026-12-29-legacy-batch-selling-unit.md`
