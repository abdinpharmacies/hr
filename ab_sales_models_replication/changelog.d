Current changes before commit:

- Replicate cashier accounts after store assignments in normal and full scheduled groups.

Files changed:
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml

b82ab6dc5 | emadco88 | 2026-12-06 | ab_sales_models_replication: schedule wallets after stores and replica assignments

- Scheduled wallet replication after stores and replica assignments.

Files changed:
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml
