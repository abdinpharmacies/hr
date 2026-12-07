## Current changes before commit:

- Allow Cashier to view pending bills without a cash or wallet account.
- Show the missing account error on Save and keep the bill pending.
- Include eligible offline bills without a store-level switch.

Files changed:

- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/models/{journal.py,journal_workflow.py,native_inventory.py}`
- `ab_sales_cashier/static/src/cashier/cashier_action.js`
- `ab_sales_cashier/i18n/{ar.po,ar_001.po}`
- `ab_sales_cashier/changelog.d/2026-12-07-missing-wallet-on-save.md`
