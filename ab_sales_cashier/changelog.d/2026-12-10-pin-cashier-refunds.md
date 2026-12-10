625b55fb | emadco88 | 2026-12-08 | ab_sales_cashier/ UPD allow PIN-authorized internal users to collect payments

- Allowed PIN-authorized internal users to collect sale payments while keeping refund and drawer handover privileges unchanged.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-branch-pos-permissions.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml

Current changes before commit:

- Let internal users with an active, store-authorized employee Cashier PIN session list, open, print, and refund eligible returns without an Odoo cashier group.
- Keep drawer handover permissions and the existing posted-return, settled-original, and duplicate-refund checks unchanged.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-10-pin-cashier-refunds.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
