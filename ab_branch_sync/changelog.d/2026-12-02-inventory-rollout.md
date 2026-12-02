# ab_branch_sync

ccb73f00 | hossam elsheikh | 2026-12-01 | ab_branch_sync: Reconcile shortages from POS and pulse pending receipts every 10s

- Reconcile shortages in POS and repeat the pending purchase receipt alert.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-01-pending-receipt-alert.md
- ab_branch_sync/changelog.d/2026-12-01-shortage-resolution.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.scss
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.xml
- ab_branch_sync/static/src/pos/shortage_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.xml
- ab_branch_sync/workflow.md

Current changes before commit:

- Report branch cutoff state and confirm a full replacement of sellable stock by product and batch.
- Apply employee screen and action permissions to stock operations and POS purchase receipts.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-02-employee-stock-permissions.md
- ab_branch_sync/changelog.d/2026-12-02-inventory-rollout.md
- ab_branch_sync/changelog.d/2026-12-02-transfers.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/__init__.py
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/product.py
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.js
- ab_branch_sync/workflow.md
