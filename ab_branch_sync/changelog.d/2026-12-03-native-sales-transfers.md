c3140642 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/stock balances at all stores

- Show all active stores in the POS stock balance lookup and add search and filters.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-03-pos-store-balances.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/pos.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/store_balances_dialog.js
- ab_branch_sync/static/src/pos/store_balances_dialog.xml
- ab_branch_sync/views/pos_store_balances.xml
- ab_branch_sync/workflow.md

Current changes before commit:

- Document the employee POS transfer permissions and how central authorizes the branch’s existing native sales key.

Files changed:

- ab_branch_sync/changelog.d/2026-12-03-native-sales-transfers.md
- ab_branch_sync/workflow.md
