Current changes before commit:

- Let internal users close the drawer from an active, store-authorized employee Cashier PIN session without a separate Odoo Cashier group.
- Hide Close Cashier when the PIN workspace is locked or signed out. Preserve drawer ownership and store checks on the server.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-10-pin-cashier-handover.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/static/src/cashier/cashier_action.xml

Branch verification (`abdin_replica19`): an existing internal-only account with a Cashier PIN session passed handover authorization for store `1`. The four handover endpoints rejected missing PIN sessions, and a real active employee session without the Cashier permission was denied. Odoo health and login passed after reloading the service.

No drawer was closed during verification; end-to-end delivery remains to be verified with an actual cashier count.

65130f32 | emadco88 | 2026-12-10 | ab_sales_cashier: allow refunds with an authorized cashier PIN

- Allowed eligible refunds with a store-authorized cashier PIN. At that time drawer handover still required a separate Odoo group.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/changelog.d/2026-12-10-pin-cashier-refunds.md
- ab_sales_cashier/models/ab_sales_cashier_api.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal_workflow.py
