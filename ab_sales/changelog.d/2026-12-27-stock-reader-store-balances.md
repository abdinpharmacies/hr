## 2d214c50955ef5c18e835e00a12c12f67a4945ac - emadco88 - 2026-12-26

Original commit subject: ab_sales/Fix: read Call Center stock balances from Central

- Use a Central stock snapshot for the Call Center balance popup.

Files changed:
- `BRANCH_API_WORKFLOW.md`
- `models/ab_product_balance_wizard.py`
- `models/ab_sales_all_store_balance.py`
- `models/ab_sales_central_balance.py`
- `changelog.d/2026-12-26-central-stock-popup.md`

## Current changes before commit:

- Use the Central Sales Stock API Reader endpoint without sending the CRM replica serial, database UUID, or selected store.
- Reuse the Branch Store Balances layout, store search, Balance tab and Zero Stock tab. Distinguish confirmed zero from an unavailable balance.
- Do not fall back to cached totals after an explicit Central denial or use display data for checkout.

Files changed:
- `models/ab_sales_central_balance.py`
- `models/ab_sales_pos_api.py`
- `static/src/pos/pos_action.js`
- `static/src/pos/store_totals_dialog.js`
- `static/src/pos/store_totals_dialog.xml`
- `static/src/pos/store_totals_dialog.scss`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-27-stock-reader-store-balances.md`
