Current changes before commit:

- Retire external sales-status and balance import jobs without changing cashier or master data replication.

Files changed:
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml

3148de5b6 | emadco88 | 2026-12-06 | ab_sales_models_replication/ UPD ab_sales_cashier_account replication

- Replicate cashier accounts after store assignments in normal and full scheduled groups.

Files changed:
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml
