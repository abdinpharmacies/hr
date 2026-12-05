Current changes before commit:

- Use the branch-local original sale for return journal dependencies and shortage resolution.
- Keep the branch-origin document identity in outgoing synchronization payloads and preserve return access rules.
- Repair existing conflict markers that prevented Odoo from loading either Arabic catalog during the upgrade.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-05-return-origin.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/sales.py
- ab_branch_sync/security/record_rules.xml

e8a3db8e9 | emadco88 | 2026-12-05 | ab_branch_sync/ UPD Reuse Sales POS receipt and shortage dialogs while retaining enrollment checks

- Reused POS receipt and shortage dialogs with branch enrollment checks.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-05-online-stock-actions.md
- ab_branch_sync/models/purchase_receipt.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.scss
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.xml
- ab_branch_sync/static/src/pos/shortage_dialog.js
- ab_branch_sync/static/src/pos/shortage_dialog.xml
- ab_branch_sync/workflow.md
