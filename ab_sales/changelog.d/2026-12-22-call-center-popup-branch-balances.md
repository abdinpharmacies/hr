Commit: 8230d31161fb02fb95df4c14ca6807a58a071b80
Author: Alhassan Hossny
Date: 2026-12-15
Original commit subject: ab_sales/fix: allow scoped stores and refresh Branch returns

- Added the Central balance reader and separated its display cache from selected Branch stock.

Files changed:
- ab_sales/models/ab_sales_central_balance.py
- ab_sales/models/ab_sales_all_store_balance.py
- ab_sales/models/ab_product_balance_wizard.py
- ab_sales/models/ab_sales_inventory.py
- ab_sales/models/branch_services.py
- ab_sales/static/src/pos/store_balance_rows.js
- ab_sales/static/src/pos/store_balance_rows.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po

Current changes before commit:

- Read the selected store's company-wide Central stock snapshot directly in the Call Center balance popup.
- Show every returned branch, including zero balances, and mark missing or unavailable values without changing checkout stock.
- Keep the existing scoped cache as a clearly marked fallback when the live popup read fails.
- Verify the local Central HTTPS certificate with the configured CA bundle for both balance readers.
- Verified multiple branches, zero balances, missing products, invalid responses, and selected-store routing with mocked Central responses on `callcenter19`.
- Confirmed the restored local Central endpoint returns 100 branches versus 61 through the older reader, and verified the popup against the real local response without changing checkout inventory.
- Upgraded `ab_sales` successfully on an isolated copy of `callcenter19` and verified a disallowed store cannot trigger the popup read.
- Confirmed an `ar_001` action name differs from `en_US` after the upgrade.
- Upgraded `ab_sales` on `callcenter19` and verified the running HTTP popup returns 100 branches while leaving the selected Branch checkout cache unchanged.

Files changed:
- ab_sales/models/ab_sales_central_balance.py
- ab_sales/models/ab_product_balance_wizard.py
- ab_sales/static/src/pos/pos_action.js
- ab_sales/changelog.d/2026-12-22-call-center-popup-branch-balances.md
