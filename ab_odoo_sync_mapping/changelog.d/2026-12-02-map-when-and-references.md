# Map when source records are ready

Recent related commit: `0bfd8d0032a31b96ff548f1fcb0225f43561a473`
Author: emadco88
Date: 2026-12-02
Original subject: ab_odoo_sync_mapping/ UPD remove queue_job logic

Current changes before commit:

- Configure **Map When** on each apply profile. Apply sales headers in Pending or Saved and returns in Saved by default, without dropping nonmatching uploads.
- Wait for a mapped header from the same branch before publishing sales or return lines. Apply only the latest changed revision per batch, with headers before lines.
- Stop creating placeholders or reserving IDs in the mapper. Keep missing store, customer, and other required relationship data in **Received Uploads** until its reference exists.
- Apply sales totals when optional promotions are missing, show the missing promotion IDs, and link only existing promotions without changing foreign keys.
- Keep replay manual. Upgrade existing settings without applying historical uploads or modifying master records.
- Translate the new controls and statuses in both Arabic catalogs.

Validation:

- Passed clean installation and a targeted 19.0.1.8.0 → 19.0.1.9.0 upgrade on disposable Odoo databases. The upgrade kept existing uploads and auto-apply settings unchanged.
- Verified domain validation and waiting, newest-revision mapping, header/line order, branch isolation, promotion replay, missing master records, rejection/archive updates, and replay permissions.
- Both Arabic catalogs passed `msgfmt --check-format`; the new Arabic field label and waiting filter were verified at runtime.

Files changed:

- `README.md`
- `__manifest__.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `migrations/19.0.1.9.0/end-migration.py`
- `models/__init__.py`
- `models/ab_odoo_sync_apply_profile.py`
- `models/ab_odoo_sync_identity.py`
- `models/ab_odoo_sync_mapping_service.py`
- `models/ab_odoo_sync_upload_record.py`
- `models/payload_domain.py`
- `views/mapping_views.xml`
- `changelog.d/2026-12-02-map-when-and-references.md`
