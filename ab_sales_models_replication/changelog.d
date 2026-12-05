Current changes before commit:

- Remove obsolete pricing metadata and operational inventory/status cron jobs from the ERP scheduler; declare the promotion master dependency.

Files changed:
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml

Recent commit: 0687472d3 | emadco88 | 2026-11-11 | NEW INIT from dev-central19

Current changes before commit:

- Replicate canonical product units before product records.

Files changed:

- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/changelog.d
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml

commit 3db5d596c9429ff082c3fe9b0466692b945f788f
Author: emadco88 <emadco88@gmail.com>
Date:   2026-07-28T15:21:42+03:00

    INIT commit pos19

- INIT commit pos19.

Files changed:

- ab_sales_models_replication/__init__.py
- ab_sales_models_replication/__manifest__.py
- ab_sales_models_replication/ab_replicate_cron.csv
- ab_sales_models_replication/data/ab_odoo_replication_cron_jobs.xml
- ab_sales_models_replication/models/__init__.py
- ab_sales_models_replication/static/description/icon.png
