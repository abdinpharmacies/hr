6ca63273 — Alhassan Hossny — 2026-12-14 — ab_sales: match production replica store fallback

- Kept Call Center store selection aligned with the production replica scope.

Files changed:
- `models/ab_sales_branch_api_client.py`
- `models/ab_sales_header.py`
- `models/ab_sales_pos_api.py`
- `models/ab_sales_return_header.py`
- `models/branch_services.py`
- `changelog.d/2026-12-14-production-replica-scope.md`

Current changes before commit:

- Added an encrypted, read-only Central balance client with strict response validation and a scope-bound cache.
- Separated Central display totals and popup balances from Branch checkout balances; show missing, zero, and retained values distinctly.
- Added Arabic translations for the new Central balance text.
- Suppressed refresh-failure warnings when Central has not been configured; unavailable balances remain visibly unavailable.
- Reused the existing encrypted Sales key and validated every Central-authorized store independently of Branch checkout scope.

Files changed:
- `models/__init__.py`
- `models/ab_sales_central_balance.py`
- `models/ab_sales_inventory.py`
- `models/ab_sales_all_store_balance.py`
- `models/ab_product_balance_wizard.py`
- `models/branch_services.py`
- `static/src/pos/pos_action_sales_line_balance.xml`
- `static/src/pos/pos_balance_refresh.js`
- `static/src/pos/pos_search_product_card.xml`
- `static/src/pos/store_balance_rows.js`
- `static/src/pos/store_balance_rows.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
