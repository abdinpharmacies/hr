7d7c4761 | Hossam Elsheikh | 2026-12-01 | ab_branch_sync: Sync stock in batches and approve live receipts by Odoo user

- Added batched stock synchronization and live purchase approvals by Odoo user.

Current changes before commit:

- Enable the batch, quantity and verification inputs when a shortage is ready for review. Lock them while a confirmation is pending.

- Give branch Odoo Purchase Receivers a live shortage dialog with branch count, batch selection, partial issues and recovery of an interrupted confirmation.

- Refresh the accepted sale’s confirmed issues when a shortage bill is opened for return. Validate the acknowledgment and retain the last confirmed quantities during an outage.
- Include confirmed issues in the return limit and enforce the remaining quantity at submission. Document the branch return steps.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-01-shortage-resolution.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.xml
- ab_branch_sync/workflow.md
