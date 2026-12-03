86e2c863 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/refactor

- Refreshed branch stock after receipt and sale confirmation.

Files changed:

- ab_branch_sync/changelog.d/2026-12-03-receipt-pos-refresh.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/submission_balance.js
- ab_branch_sync/workflow.md

Current changes before commit:

- Record each product’s Priced setting with the authenticated sale and check the outcome of earlier unconfirmed sales that reserve the same product.
- Check that each deduction represents whole physical units wherever the branch receives the batch conversion from central.
- Document central-first deployment and checkout behavior.

Files changed:

- ab_branch_sync/changelog.d/2026-12-03-pos-price-allocation.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/workflow.md
