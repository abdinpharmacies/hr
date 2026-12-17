91d8c194 | Hossam Elsheikh | 2026-12-17 | ab_sales_cashier: Move the balance column to Drawer Handover

- Show permitted ledger balances during counting and remove the Balance column from payment and refund dialogs.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-17-balance-during-drawer-handover.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
- ab_sales_cashier/static/src/cashier/handover.scss
- ab_sales_cashier/static/src/cashier/tender.scss

Current changes before commit:

- Show the per-store handover number, cashier, and closing time on the confirmed receipt.
- Show the amount transferred from each wallet when a handover contains treasury transfers.
- Offer a printable PDF for the confirmed or previous handover under the same cashier PIN authorization.

Files changed:

- ab_sales_cashier/__init__.py
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-17-drawer-handover-receipt.md
- ab_sales_cashier/controllers.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/report/handover_receipt.xml
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.js
- ab_sales_cashier/static/src/cashier/drawer_dialog.xml
