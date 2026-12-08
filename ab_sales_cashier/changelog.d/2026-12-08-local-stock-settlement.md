## Current changes before commit:

- Let Cashier list and settle Branch-owned sales and returns already posted
  locally, while their Central confirmation is queued.

Files changed:

- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/models/{journal_workflow.py,native_inventory.py}`
- `ab_sales_cashier/changelog.d/2026-12-08-local-stock-settlement.md`
