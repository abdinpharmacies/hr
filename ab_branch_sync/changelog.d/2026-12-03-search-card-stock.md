c48705aa | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/show all-branch stock in the green POS badge and branch stock in gray

- Show all-store stock on sale lines and the selected branch stock on the gray badge.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-03-line-stock-badge.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/store_balances_dialog.js
- ab_branch_sync/static/src/pos/store_balances_dialog.xml
- ab_branch_sync/workflow.md

Current changes before commit:

- Show the all-store total on POS product search cards using the same report as the sale line and store breakdown. Keep the gray quantity tied to the bill’s store.
- Load stock reports as product cards enter view. Show a lower bound for partial reports and a dash for unavailable stock.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-03-search-card-stock.md
- ab_branch_sync/static/src/pos/store_balances_dialog.js
- ab_branch_sync/static/src/pos/store_balances_dialog.xml
- ab_branch_sync/workflow.md
