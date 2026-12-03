f5f27ec6 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/docs

- Document the native sales key and employee POS transfer roles.

Files changed:

- ab_branch_sync/changelog.d/2026-12-03-native-sales-transfers.md
- ab_branch_sync/workflow.md

Current changes before commit:

- Show chain-wide stock on the green POS line badge using the same central availability report as the store breakdown. Refresh the total when stock synchronizes or the report is refreshed.
- Show a lower bound for partially reported stock and a dash when unavailable. Keep the gray badge and checkout quantities scoped to the bill store.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-03-line-stock-badge.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/store_balances_dialog.js
- ab_branch_sync/static/src/pos/store_balances_dialog.xml
- ab_branch_sync/workflow.md
