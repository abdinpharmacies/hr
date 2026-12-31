577480558 | demo-erp19 | 2026-12-23 | ab_transfer: Stage zero-quantity opening batch registrations

- Preserve a Central receipt for zero-quantity opening batches confirmed by their Branch.

Files changed:
- `ab_transfer/models/standalone_receipt.py`

Current changes before commit:

- Recognize confirmed zero-quantity opening registrations as authorized stock batches for later Branch sales and returns.

Files changed:
- `ab_transfer/models/standalone_receipt.py`
- `ab_transfer/changelog.d/2026-12-31-branch-stock-posting.md`
