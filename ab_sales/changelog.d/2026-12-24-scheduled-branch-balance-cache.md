Commit: c50a30a3b703a70ca18fb0fc2a517ac5b2d409c1
Author: Alhassan Hossny
Date: 2026-12-22
Original commit subject: ab_sales/fix: show all Central store balances in the POS popup

- Read the company-wide store popup from Central and retain its saved Central fallback.

Files changed:
- ab_sales/changelog.d/2026-12-22-call-center-popup-branch-balances.md
- ab_sales/models/ab_product_balance_wizard.py
- ab_sales/models/ab_sales_central_balance.py
- ab_sales/static/src/pos/pos_action.js

Current changes before commit:

- Sum refreshed, eligible Branch cache rows for Call Center aggregate displays, including zero balances. Mark products unavailable when an eligible Branch lacks a refreshed row, and report each product's oldest included refresh time.
- Show product-specific cache age and unavailable state in search, barcode, and bill-line balances while retaining live selected-Branch reads.
- Remove routine Central refresh requests from search and bill-line balance updates; preserve the popup's live Central read and saved Central fallback.
- Verified cache scenarios and access enforcement with focused checks, parsed the changed JS and XML, validated both Arabic catalogs, and upgraded `ab_sales` on `callcenter19` using isolated ports.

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
