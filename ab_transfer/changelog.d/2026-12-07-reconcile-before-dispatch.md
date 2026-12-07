## Current changes before commit:

- Require the sending store's open stock operations to be reconciled before
  starting a new dispatch instead of requiring offline Sales to be disabled.
- Keep the local reservation and original request identity when retrying an
  existing dispatch.

Files changed:

- `ab_transfer/__manifest__.py`
- `ab_transfer/README.md`
- `ab_transfer/models/workflow.py`
- `ab_transfer/i18n/{ar.po,ar_001.po}`
- `ab_transfer/changelog.d/2026-12-07-reconcile-before-dispatch.md`
