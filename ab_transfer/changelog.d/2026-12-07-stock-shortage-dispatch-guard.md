## Current changes before commit:

- Include bills awaiting stock reconciliation in the sending store's
  unresolved-operations check before dispatch.

Files changed:

- `ab_transfer/__manifest__.py`
- `ab_transfer/README.md`
- `ab_transfer/models/workflow.py`
- `ab_transfer/changelog.d/2026-12-07-stock-shortage-dispatch-guard.md`
