## Current changes before commit:

- Expose pending transfer batch definitions to the enrolled destination
  only, after verifying its pending stock movements.

Files changed:

- `ab_transfer/__manifest__.py`
- `ab_transfer/models/{__init__.py,receipt_batches.py}`
- `ab_transfer/changelog.d/2026-12-08-incoming-batch-snapshot.md`
