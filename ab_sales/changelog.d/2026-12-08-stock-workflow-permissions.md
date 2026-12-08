f034a49c | demo-erp19 | 2026-12-07 | ab_sales/ UPD Enroll HDD identities and use replica allowed stores

Current changes before commit:

- Let Central users work under their normal Odoo permissions even if they also have a Sales Stock API role.
- Keep API movement writes inside the scoped posting and receipt actions, and stop inheriting the human Inventory User role.
- Use purchase write access for releasing stock instead of requiring a second Purchase Manager role.

Files changed:

- ab_sales/STOCK_LEDGER.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-stock-workflow-permissions.md
- ab_sales/models/purchase.py
- ab_sales/models/receiver.py
- ab_sales/security/groups_sales.xml
- ab_sales/security/ir.model.access.csv
