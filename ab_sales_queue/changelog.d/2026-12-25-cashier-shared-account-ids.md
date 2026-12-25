## Recent relevant commit

- Commit: `bb546406`
- Author: emadco88
- Date: 2026-12-10
- Original subject: ab_sales_queue/ UPD for new cashier systemc sync
- Deliver cashier journals separately from stock and sales records.

Files changed:

- ab_sales_queue/models/cashier_delivery.py

## Current changes before commit:

- Send shared Odoo account IDs for journal lines and handover declarations without changing the original journal reference.

Files changed:

- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/changelog.d/2026-12-25-cashier-shared-account-ids.md
