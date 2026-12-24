Commit: 8b7ed4f393f22442979494ce3c98c4aaac689d8f
Author: Alhassan Hossny
Date: 2026-12-24
Original commit subject: ab_sales/fix: use scheduled Branch cache for Call Center balance totals

- Use the scheduled Branch cache for Call Center balance totals.

Files changed:
- ab_sales/changelog.d/2026-12-24-scheduled-branch-balance-cache.md
- ab_sales/models/ab_product_balance_wizard.py
- ab_sales/models/ab_sales_all_store_balance.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/ab_sales_ui_api.py
- ab_sales/models/branch_services.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_balance_refresh.js
- ab_sales/static/src/pos/pos_search_product_card.xml

Current changes before commit:

- Show local Bill Wizard pages immediately, then refresh statuses for the visible page without blocking the list.
- Use shorter status request deadlines and a brief retry cooldown for unavailable Branch connections.
- Show status refresh failures as temporary Odoo notifications instead of a banner above the Bill Wizard.

Files changed:
- ab_sales/changelog.d/2026-12-24-bill-wizard-page-status.md
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/models/local_bills.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js
- ab_sales/static/src/bill_wizard/bill_wizard_action.xml
