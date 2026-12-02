# ab_branch_sync

50f332fb | Hossam Elsheikh | 2026-12-02 | ab_branch_sync: Verify and acknowledge opening stock by batch

- Verify opening snapshots before enabling native stock operations.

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

Current changes before commit:

- Download opening stock on first connection and acknowledge it after local transaction completion.
- Identify existing branch activity or stock cache and retry interrupted downloads or acknowledgments.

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
