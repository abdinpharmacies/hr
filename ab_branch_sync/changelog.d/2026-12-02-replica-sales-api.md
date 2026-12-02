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

- Connect automatically on the first store stock request or checkout with the saved central parameters.
- Recheck changed replica assignments and display a store mismatch before sending a sale.

Files changed:

- ab_branch_sync/README.md
- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-replica-sales-api.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/workflow.md
