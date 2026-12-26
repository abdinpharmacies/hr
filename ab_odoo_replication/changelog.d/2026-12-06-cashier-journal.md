Current changes before commit:

- Follow store replication with cashier account replication, including store assignments.

Files changed:
- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-06-cashier-journal.md
- ab_odoo_replication/models/ab_odoo_replication_run.py
- ab_odoo_replication/views/cron_ab_odoo_replication.xml

8f0369192 | emadco88 | 2026-12-06 | ab_odoo_replication: replicate wallets after stores in default jobs

- Scheduled cashier wallet downloads after stores.

Files changed:
- ab_odoo_replication/__manifest__.py
- ab_odoo_replication/changelog.d/2026-12-05-ordinary-wallet-replication.md
- ab_odoo_replication/models/ab_odoo_replication_run.py
- ab_odoo_replication/views/cron_ab_odoo_replication.xml
