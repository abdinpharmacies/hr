01a11b1e1 | demo-erp19 | 2026-12-25 | ab_transfer: record verified Branch receipt details

- Keep verified Branch receipt details on the Central transfer record.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-25-branch-reporting-payload.md
- ab_transfer/models/workflow.py

Current changes before commit:

- Allow dispatch into pending stock for an approved destination with exactly one eligible receiving replica, even before it registers its branch identity.
- Keep branch identity validation for receipt and leave Central's manual-save restrictions unchanged.

Files changed:

- ab_transfer/changelog.d/2026-12-26-dispatch-before-branch-registration.md
- ab_transfer/models/workflow.py
