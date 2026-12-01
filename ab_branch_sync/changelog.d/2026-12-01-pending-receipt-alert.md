7d7c4761 | Hossam Elsheikh | 2026-12-01 | ab_branch_sync: Sync stock in batches and approve live receipts by Odoo user

- Added live branch purchase receipts and the pending count on the POS.

Current changes before commit:

- Highlight pending receipts in amber. Pulse twice every 10 seconds while receipts are waiting and restart the pulse immediately when the count rises. Respect the device's reduced-motion preference.
- Let the receiver enable a quiet chime in the receipts dialog for increases reported while the POS is visible.

Files changed:

- ab_branch_sync/changelog.d/2026-12-01-pending-receipt-alert.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/static/src/pos/central_status.scss
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.xml
- ab_branch_sync/static/src/pos/shortage_dialog.js
