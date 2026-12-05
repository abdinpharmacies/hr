Current changes before commit:

- Expose wallets to the authorized transport role through read-only model access and retire the custom wallet download endpoint.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-ordinary-wallet-replication.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/security/ir.model.access.csv

9e471dd75 | emadco88 | 2026-12-05 | ab_sales_cashier: make wallets with no assigned stores available to all stores

- ab_sales_cashier: make wallets with no assigned stores available to all stores.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-global-wallets.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/security/record_rules.xml
