## Current changes before commit:

- Let an enrolled store's stock poster read the batch definitions of a
  specific released purchase receipt at its reviewed revision.
- Leave the receipt confirmation payload and idempotency unchanged.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/models/{__init__.py,receipt_batches.py}`
- `ab_sales/changelog.d/2026-12-08-receipt-batch-snapshot.md`
