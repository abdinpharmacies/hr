# Shared CRM workspace

Baseline inspected: 2138b0bb6cfb8f3d9b22badd379d27f93f52d8d3 | Alhassan Hossny | 2026-12-06 | ab_crm_messaging/FIX: move messaging accounts under Channels

Current changes before commit:

- Authorize by staff/service role and assigned source account; enforce channel consistency for queued operations and events, and preserve private media and receipt checks.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/connection.py`
- `models/edits.py`
- `models/media.py`
- `models/messaging.py`
- `models/read_receipts.py`
- `security/record_rules.xml`
- `views/views.xml`
