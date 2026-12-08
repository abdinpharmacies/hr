## Current changes before commit:

- Let Cashier collect and journal a bill awaiting stock reconciliation.
- Notify the cashier that payment was recorded and stock still needs reconciliation.

Files changed:

- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/models/native_inventory.py`
- `ab_sales_cashier/static/src/cashier/cashier_action.js`
- `ab_sales_cashier/i18n/{ar.po,ar_001.po}`
- `ab_sales_cashier/changelog.d/2026-12-07-collect-stock-shortages.md`
