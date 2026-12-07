# Shared CRM workspace

Baseline inspected: b4eb867696e3a105b53dd4014bf3d9e52bbd1240 | Alhassan Hossny | 2026-12-06 | ab_crm_website/FIX: simplify product review to catalog links

Current changes before commit:

- Use account and channel routing for website identities, orders, sessions, media and targets; retain order evidence and separate timelines, locking intake by source account.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `controllers/adapter.py`
- `models/adapter.py`
- `models/chat.py`
- `models/media.py`
- `models/read_index.py`
- `models/targets.py`
- `security/security.xml`
- `views/views.xml`
