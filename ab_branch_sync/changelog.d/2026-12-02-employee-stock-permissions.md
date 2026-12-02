ccb73f00 | hossam elsheikh | 2026-12-01 | ab_branch_sync: Reconcile shortages from POS and pulse pending receipts every 10s

Current changes before commit:

- Authorize counts, pages and approvals using the active employee and store. Keep shortage authorization separate.
- Reset the receipt dialog when employees lock or switch the POS session.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.js
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-12-02-employee-stock-permissions.md

