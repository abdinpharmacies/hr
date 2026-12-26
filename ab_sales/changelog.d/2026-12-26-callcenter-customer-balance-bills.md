Commit: 0aa95c98a4aa06d1d787e6ba969f21af0337c2c8
Author: Alhassan Hossny
Date: 2026-12-24
Original commit subject: ab_sales/fix: speed up bill refresh and refine Call Center dialogs

- Load local Bill Wizard pages before visible status refreshes.
- Keep the selected Branch in customer lookup.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/ab_sales_branch_rpc_config.py
- ab_sales/models/local_bills.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js
- ab_sales/static/src/pos/pos_action.js
- ab_sales/static/src/pos/pos_action.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-24-bill-wizard-page-status.md
- ab_sales/changelog.d/2026-12-24-close-pending-return.md
- ab_sales/changelog.d/2026-12-24-pos-customer-branch.md
- ab_sales/static/src/bill_wizard/bill_wizard_action.xml
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js

Commit: 8b7ed4f393f22442979494ce3c98c4aaac689d8f
Author: Alhassan Hossny
Date: 2026-12-24
Original commit subject: ab_sales/fix: use scheduled Branch cache for Call Center balance totals

- Use scheduled Branch stock cache for Call Center balance totals.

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
- Read customer identity directly from Central and select only an identical replicated Callcenter ID and code.
- Register new customers once through the selected Branch, preserving details while replication is pending or Central is unavailable.
- Submit bills with customer details and no Branch customer relation when Branch has not replicated the selected customer.
- Read Central popup totals with the configured read-only connection and retain the cached fallback.
- Poll Branch bill status only from Bill Wizard Search and skip in-flight sales and returns during manual and scheduled refreshes.

Files changed:
- ab_sales/models/ab_sales_branch_api_client.py
- ab_sales/models/ab_sales_central_balance.py
- ab_sales/models/branch_bills.py
- ab_sales/models/branch_services.py
- ab_sales/models/local_bills.py
- ab_sales/static/src/bill_wizard/bill_wizard_action.js
- ab_sales/static/src/pos/pos_action.js
- ab_sales/changelog.d/2026-12-26-callcenter-customer-balance-bills.md
