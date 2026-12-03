7d7c4761d75acd549a5b603782ba5df25eace8e3 | Hossam Elsheikh | 2026-12-01 | ab_branch_sync: Sync stock in batches and approve live receipts by Odoo user

- Preserve the existing inventory cache and live receipt workflow.

Files changed:

- ab_branch_sync/workflow.md

Current changes before commit:

- Document the separate Model API and independent recovery while leaving Inventory runtime unchanged.

- Document the shared model connection and stable employee reference behavior alongside the existing inventory workflow.
- Record the actual local cycle, current scheduler intervals and the distinction between Branch cash records and Central settlement statuses.
- Document the Central model picker and filtered field choices without changing Branch runtime behavior.
- Link the verified manual procedure and required permissions in the Central API cycle guide.

Files changed:

- ab_branch_sync/workflow.md
