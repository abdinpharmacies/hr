1b669f65 | Alhassan Hossny | 2026-12-27 | ab_sales/ FIX popup stores stock window

- Added Call Center stock distribution and separated selected-Branch and all-store balance displays.

Files changed relevant to this update:
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/branch_services.py`
- `ab_sales/models/local_bills.py`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/static/src/pos/pos_action.xml`
- `ab_sales/static/src/pos/stock_distribution.js`
- `ab_sales/static/src/pos/stock_distribution.xml`

Current changes before commit:

- Offer the serving Branch's verified package, price and stock quantity for each versioned group, including groups that share price and expiry.
- Preserve the package's UoM and group through sale submission and retry. Keep legacy connections on their supported API and suppress misleading catalog-unit balances for mixed packages.
- Use the original sold line's UoM category when preparing or editing a native Branch return.
- Keep the balance cell target that the POS balance extension replaces so the inherited template renders.

Files changed:
- `ab_sales/changelog.d/2026-12-29-branch-selling-packages.md`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_return_ui_api.py`
- `ab_sales/models/branch_services.py`
- `ab_sales/models/local_bills.py`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/static/src/pos/pos_action.xml`
- `ab_sales/static/src/pos/pos_balance_refresh.js`
- `ab_sales/static/src/pos/stock_distribution.js`
- `ab_sales/static/src/pos/stock_distribution.xml`
