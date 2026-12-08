## Current changes before commit:

- Validate the catalog-price sale exception against the current catalog and
  highest sellable batch price in the Central-owned store.
- Preserve the charged price on the received invoice and deduct the actual
  batch through the existing stock workflow.

Files changed:

- `ab_sales/models/receiver.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/changelog.d/2026-12-08-pos-catalog-price.md`
