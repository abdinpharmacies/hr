## Recent relevant commit

- Commit: `b6af7b36`
- Author: emadco88
- Date: 2026-12-25
- Original subject: ab_transfer: resolve incoming transfer stores by record ID
- Resolved sender and receiver stores by shared ID.

Files changed: `models/workflow.py`, `changelog.d/2026-12-25-shared-store-ids.md`.

## Current changes before commit:

- Include the selected employee's shared ID in newly queued transfer receipts; keep previously queued events unchanged.

Files changed: `__manifest__.py`, `models/workflow.py`, `changelog.d/2026-12-25-branch-reporting-payload.md`.
