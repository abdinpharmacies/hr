# Shared CRM workspace

Baseline inspected: ddc56e20df09b95632287c0971500b7cff178808 | Alhassan Hossny | 2026-12-06 | ab_crm_dashboard/Perf:Improve navy gradient header, colored metric icons, rounded cards, cleaner filters, and status badges.

Current changes before commit:

- Remove ownership filters and per-company health scans; retain source channel filters and staff access.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `models/channel_health.py`
- `models/dashboard.py`
- `static/src/dashboard.js`
- `static/src/dashboard.xml`
- `tests/test_dashboard.py`
