## 2d214c50955ef5c18e835e00a12c12f67a4945ac - emadco88 - 2026-12-26

Original commit subject: ab_sales/Fix: read Call Center stock balances from Central

- Read the POS popup balance through Central's all-branches endpoint.
- Keep the popup read separate from inline totals and checkout stock.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `models/ab_product_balance_wizard.py`
- `models/ab_sales_all_store_balance.py`
- `models/ab_sales_central_balance.py`
- `changelog.d/2026-12-26-central-stock-popup.md`

## Current changes before commit:

- Read POS search-card totals from Central while refreshing the selected Branch balance independently.
- Show a verified Central snapshot as Cached when a current Central total is unavailable; show a dash when no verified snapshot exists.
- Keep the searchable all-branches dialog and its scoped browser snapshot fallback.
- Show the selected store's verified live Branch balance in the dialog and retain Central's different value and all-store total with their source labels.
- Show the selected store from Branch even when Central has no store rows available.
- Pass the active POS employee session to Branch balance refreshes so successful live reads replace stale card values.
- Start the Central search-card read as soon as results arrive and accept it by bill, store, and search identity without waiting for the popup.
- Preserve the restored balance diagnostics, Arabic translations, and workflow documentation.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `changelog.d/2026-12-27-store-balances-dialog.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/ab_sales_central_balance.py`
- `static/src/pos/pos_action.js`
- `static/src/pos/pos_action_sales_line_balance.xml`
- `static/src/pos/pos_search_product_card.xml`
- `static/src/pos/pos_balance_refresh.js`
- `static/src/pos/store_totals_dialog.js`
- `static/src/pos/store_totals_dialog.xml`
