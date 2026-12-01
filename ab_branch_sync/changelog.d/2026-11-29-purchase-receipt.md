# ab_branch_sync

bb883b2c | Hossam Elsheikh | 2026-11-17 | ab_branch_sync/DOCS: clarify inventory origin serials and user-form changes

Files changed:

- ab_branch_sync/changelog.d/2026-11-17-inventory-origin-workflow.md
- ab_branch_sync/workflow.md


Current changes before commit:

- Show the active branch’s pending receipt count in red on the POS tag. Fetch it on opening and every 10 minutes, and update it as receipts are reviewed or approved.

- Authenticate legacy central connections and show stock availability in the Connect action and POS. Preserve the journal and stock cache until a native central completes enrollment.
- Open pending receipts directly from the POS connection bar, navigate between invoices and confirm the reviewed revision online. New approvals go directly to central.

Files changed:

- ab_branch_sync/changelog.d/2026-11-29-purchase-receipt.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/__init__.py
- ab_branch_sync/models/access.py
- ab_branch_sync/models/enrollment.py
- ab_branch_sync/models/ir_config_parameter.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/workflow.md
- ab_branch_sync/__manifest__.py
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.xml
