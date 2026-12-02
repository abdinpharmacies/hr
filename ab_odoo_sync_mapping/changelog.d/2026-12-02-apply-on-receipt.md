# Apply uploads on receipt

Recent related commit: `e783aec81dd72de47e9d7b2fdb7ac738fbac56e0`
Author: hossam elsheikh
Date: 2026-11-02
Original subject: ab_odoo_sync_mapping: accept source keys and fix config

Current changes before commit:

- Apply new uploads and newer revisions before acknowledging delivery when **Apply on Receipt** is enabled. Preserve the existing profile configuration and branch acknowledgement format.
- Retain the raw upload and show the mapping failure reason without retrying the upload or losing successful mappings from the batch.
- Make backlog replay an explicit **Reapply Mapping** action. Profile edits, duplicate deliveries, and older revisions do not trigger replay.
- Remove the report-side queue dependency, job and cron definitions, and queue controls. On upgrade, cancel only the legacy mapping jobs, move queued uploads to Pending, and do not replay the backlog.
- Update the English and Arabic labels and deployment instructions.

Validation:

- Clean Odoo installation without the queue addon; verified that a mapping failure rolls back target and identity changes, keeps the payload, and allows manual replay. Verified public users cannot replay stored uploads.
- Verified authenticated HTTP delivery, newer and duplicate revisions, and mirror branch isolation on a disposable database. A 1,000-row synthetic mirror insert batch took 7.56 seconds, including HTTP and commit.
- Targeted upgrades from 19.0.1.7.3 and 19.0.1.6.0 passed on disposable databases. Verified the Arabic view and profile label after upgrade; both catalogs passed `msgfmt --check-format`.

Files changed:

- `README.md`
- `__manifest__.py`
- `controllers/report.py`
- `data/crons.xml` (removed)
- `data/queue_jobs.xml` (removed)
- `i18n/ar.po`
- `i18n/ar_001.po`
- `migrations/19.0.1.7.0/post-migration.py` → `migrations/19.0.1.7.0/end-migration.py`
- `migrations/19.0.1.8.0/end-migration.py`
- `migrations/19.0.1.8.0/post-migration.py`
- `models/ab_odoo_sync_apply_profile.py`
- `models/ab_odoo_sync_mapping_service.py`
- `models/ab_odoo_sync_upload_record.py`
- `views/mapping_views.xml`
- `changelog.d/2026-12-02-apply-on-receipt.md`
