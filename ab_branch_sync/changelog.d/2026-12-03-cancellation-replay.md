40c468f3b67d3be33c28b9be4319f1f7e127dae4 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/priced refactor

- Align POS stock availability, sale pricing and checkout reservation evidence.

Files changed:

- ab_branch_sync/models/cache.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/workflow.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/changelog.d/2026-12-03-pos-price-allocation.md

Current changes before commit:

- Document the existing cancellation event's scoped central replay authorization while retaining administrator-only branch cancellation.
- Verify live and snapshot stock, receipt, sale, collection, return, refund, cancellation, outage and retry cycles in isolated branch/central databases.

Files changed:

- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-12-03-cancellation-replay.md
