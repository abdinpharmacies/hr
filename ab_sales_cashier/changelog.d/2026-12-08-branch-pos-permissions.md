0943710a | emadco88 | 2026-12-08 | ab_sales_cashier/UPD: keep cashier posting local and support queued delivery

Current changes before commit:

- Allow PIN-authorized internal Branch users to open and save sale payments; keep refund and drawer handover privileges unchanged.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-branch-pos-permissions.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
- ab_sales_cashier/models/native_inventory.py
- ab_sales_cashier/static/src/cashier/cashier_action.js
- ab_sales_cashier/static/src/cashier/cashier_action.xml

Live verification: employee `164` and internal account `2449` collected
EGP 438 for real bill `217105` through the PIN-based Cashier API. Branch
posted one journal (`33`) and one line (`31`). Listing invoices without a PIN
and opening Drawer Handover from that account were both denied.
Central acknowledged the payment status as receipt `87`; the separate
cashier journal upload got HTTP 403 (Branch job `941331`). No Central
transport role was changed.
