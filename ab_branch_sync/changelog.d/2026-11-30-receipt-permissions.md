bb883b2c | Hossam Elsheikh | 2026-11-17 | ab_branch_sync/DOCS: clarify inventory origin serials and user-form changes

- Documented branch inventory enrollment and account configuration.

Current changes before commit:

- Let the signed-in Odoo Purchase Receiver review and approve live receipts in their assigned store before employee PIN login. Sales Managers retain read access.
- Show the receipt tag independently of employee stock synchronization. Attribute confirmations to the Odoo login and include the employee only for an active session of the same user and store.

Files changed:

- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/central_status.scss
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-11-30-receipt-permissions.md
