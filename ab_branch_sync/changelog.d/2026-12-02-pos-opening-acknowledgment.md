# ab_branch_sync

a6972e66 | Hossam Elsheikh | 2026-12-02 | ab_branch_sync/modifiy connection

- Load opening stock into fresh branches and acknowledge the verified snapshot.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-fresh-branch.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/workflow.md

Current changes before commit:

- Keep verified opening stock when the POS checks readiness before acknowledgment. Resume enrollment for the selected store on its next request.
- Identify the pending store, rollout stage and reported issue in connection feedback.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-pos-opening-acknowledgment.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/rollout.py
