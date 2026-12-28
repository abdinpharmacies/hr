37ade782e | emadco88 | 2026-12-10 | Apply submitted Branch password resets once

- Avoid replaying an already applied Branch password submission.

Files changed:
- `ab_odoo_replication/models/ab_odoo_replication.py`

Current changes before commit:

- Refresh the Central replica catalog and its allowed stores before downloading cashier accounts.
- Include older source records in full downloads and preserve the normal checkpoint during a targeted backfill.

Files changed:
- `ab_odoo_replication/README.md`
- `ab_odoo_replication/__manifest__.py`
- `ab_odoo_replication/changelog.d/2026-12-28-replica-enrollment-backfill.md`
- `ab_odoo_replication/models/ab_odoo_replication.py`
- `ab_odoo_replication/models/ab_odoo_replication_run.py`
- `ab_odoo_replication/views/cron_ab_odoo_replication.xml`
