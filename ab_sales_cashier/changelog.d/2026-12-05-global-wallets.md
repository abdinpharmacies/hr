Current changes before commit:

- An active wallet with no assigned stores is available to each authorized store. Preserve historical reconciliation when restricting a formerly global wallet.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-global-wallets.md
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/security/record_rules.xml

3ddb5d0f3 | emadco88 | 2026-12-05 | ab_sales_cashier: add central wallets, blind drawer handover and treasury transfers

- Added Central treasury and online cashier handovers.

Files changed:
- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/__init__.py
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-05-wallet-handover.md
- ab_sales_cashier/controllers/__init__.py
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/wallet.py
- ab_sales_cashier/security/handover_groups.xml
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/views/wallet_handover.xml
