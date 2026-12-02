# ab_branch_sync

f50b0748 | Hossam Elsheikh | 2026-12-02 | ab_branch_sync/snapshot workflow repair

- Retain the opening snapshot until central acknowledges it.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-pos-opening-acknowledgment.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/rollout.py

Current changes before commit:

- Use store selection in POS to connect and move the manager journal under Sales configurations.
- Document the central API account’s required store assignment and the steps to verify a sale.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-connection-menus.md
- ab_branch_sync/views/operations.xml
- ab_branch_sync/workflow.md
