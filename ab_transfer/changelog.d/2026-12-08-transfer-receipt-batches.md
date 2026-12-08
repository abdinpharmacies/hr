## Current changes before commit:

- Import batch definitions from the original incoming transfer before receipt.
- Use `res_id` to resolve Central batch IDs during search, dispatch, and receipt.

Files changed:

- `ab_transfer/__manifest__.py`
- `ab_transfer/README.md`
- `ab_transfer/models/workflow.py`
- `ab_transfer/changelog.d/2026-12-08-transfer-receipt-batches.md`
