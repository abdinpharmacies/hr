40c468f3 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/priced refactor

- Sent the branch Priced setting with each sale and checked unresolved stock reservations before checkout.

Files changed:

- ab_branch_sync/changelog.d/2026-12-03-pos-price-allocation.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/rollout.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/workflow.md

Current changes before commit:

- Load all active stores from the central availability API for an authenticated POS employee.
- Search by store name or code and combine stock status with store assignment. Keep filters on refresh and display unknown quantities explicitly.
- Add English and Arabic labels and document the store balance lookup.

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
