Current changes before commit:

- Guide blind counts with account cards, a count indicator, keyboard navigation and explicit zero balances.
- Show remaining declared funds after treasury transfers, validate before confirmation, and return from previous results without losing input.

Files changed:
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-06-handover-dialog.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/handover.scss

d6ef17528 | emadco88 | 2026-12-06 | ab_sales_cashier/ UPD Enter to save

- Added Enter to submit valid tender allocations.

Files changed:
- ab_sales_cashier/changelog.d/2026-12-06-enter-to-save.md
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
