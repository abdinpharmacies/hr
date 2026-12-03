92388d2f | Hossam Elsheikh | 2026-12-02 | ab_branch_sync/refactoring

- Live branches read batch balances and selling units from central.

Current changes before commit:

- Refresh the approving till’s current product search and draft stock after central confirms a receipt, including when the receipt dialog closes during approval.
- Restrict stock-filtered searches to the selected store’s central stock codes so unrelated branch catalog entries cannot block a match.
- Show the central result after Submit, keep unconfirmed live-stock invoices locked and refresh displayed stock after acceptance.

Files changed:

- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/submission_balance.js
- ab_branch_sync/models/cache.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/central_status.xml
- ab_branch_sync/static/src/pos/purchase_receipt_dialog.js
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-12-03-receipt-pos-refresh.md
