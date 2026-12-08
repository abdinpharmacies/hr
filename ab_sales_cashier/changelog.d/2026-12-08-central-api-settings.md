e58f977b | demo-erp19 | 2026-12-08 | ab_sales_cashier/ UPD store Branch journal and line IDs and metadata

Current changes before commit:

- Settings administrators inherit Cashier Handover API without granting a cashier operating role on Branch.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-central-api-settings.md
- ab_sales_cashier/security/handover_groups.xml

Live verification: Retried existing Branch journal 33 (job 941331) successfully. Central journal 4 and line 2 preserve the same payment reference for EGP 438; receipts 86 and 87 were unchanged.
