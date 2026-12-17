ae7cd73d | Hossam Elsheikh | 2026-12-15 | ab_sales_cashier/Drawer Handover now displays Short and Over in separate columns. Shortages appear in red as 12.25, overages appear in green as (5.75), and empty cells show -

- Show shortages and overages in separate columns on the handover receipt.

Files changed:

- ab_sales_cashier/static/src/cashier/drawer_dialog.xml

Current changes before commit:

- Show each permitted account balance alongside the declaration during Drawer Handover.
- Remove balances from Collect Payment and Issue Refund while retaining their account and amount controls.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-17-balance-during-drawer-handover.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/handover.scss
- ab_sales_cashier/static/src/cashier/tender.scss
