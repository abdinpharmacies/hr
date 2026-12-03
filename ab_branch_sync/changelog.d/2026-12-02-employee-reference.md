7d7c4761d75acd549a5b603782ba5df25eace8e3 | Hossam Elsheikh | 2026-12-01 | ab_branch_sync: Sync stock in batches and approve live receipts by Odoo user

- Retain the existing stock and receipt workflow.

Files changed:

- ab_branch_sync/models/sales.py
- ab_branch_sync/__manifest__.py
- ab_branch_sync/workflow.md

Current changes before commit:

- Use the existing cost-center code for employees with blank accid, matching Central's related field.
- Preserve strict unique-reference validation; identify model and record in missing-identity errors.

Files changed:

- ab_branch_sync/models/sales.py
- ab_branch_sync/__manifest__.py
- ab_branch_sync/workflow.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/changelog.d/2026-12-02-employee-reference.md
