# ab_branch_sync

f50b0748 | Hossam Elsheikh | 2026-12-02 | ab_branch_sync/snapshot workflow repair

- Restored branch snapshot enrollment and acknowledgment.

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

- Connect fresh POS stores to their live central stock and read balances on demand.
- Require connectivity for sales and returns and central inventory confirmation before settlement.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-live-central-stock.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/submission_balance.js
- ab_branch_sync/workflow.md
