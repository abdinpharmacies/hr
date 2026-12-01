bb883b2c | Hossam Elsheikh | 2026-11-17 | ab_branch_sync/DOCS: clarify inventory origin serials and user-form changes

- Documented inventory origin serials and changes to the user form.

Current changes before commit:

- Preserve historical queue entries when receiving a new opening, refresh acknowledged purchase batches and prevent sales of products held for unit reconciliation.

- Document how central selects the product unit shown on branch purchase receipts.

Files changed:

- ab_branch_sync/models/operation.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-11-29-store-ledger.md
