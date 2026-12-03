c48705aa | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/show all-branch stock in the green POS badge and branch stock in gray

- Show chain-wide and selected-branch stock separately on POS lines.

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

- Download stock for each enrolled live store and retain its batch quantities, prices, selling units and expiry dates for offline sales. Deduct outstanding local reservations when displaying or selling stock.
- Allow local approval, collection, eligible returns and refunds during a central outage. Replay the original queued transactions after reconnection and make returned stock available after central confirms it.

Files changed:

- ab_branch_sync/README.md
- ab_branch_sync/__manifest__.py
- ab_branch_sync/changelog.d/2026-12-03-offline-checkout.md
- ab_branch_sync/i18n/ar.po
- ab_branch_sync/i18n/ar_001.po
- ab_branch_sync/models/cache.py
- ab_branch_sync/models/ir_config_parameter.py
- ab_branch_sync/models/operation.py
- ab_branch_sync/models/pos.py
- ab_branch_sync/models/sales.py
- ab_branch_sync/static/src/pos/central_status.js
- ab_branch_sync/static/src/pos/submission_balance.js
- ab_branch_sync/workflow.md
