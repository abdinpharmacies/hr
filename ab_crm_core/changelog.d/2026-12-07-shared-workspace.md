# Shared CRM workspace

Baseline inspected: 7923f2f650fa11f25ff0adad0573e3eaa6a7c322 | Alhassan Hossny | 2026-12-03 | ab_crm_core/FIX: replace staff-list access with module permissions

Current changes before commit:

- Remove active CRM ownership fields and rules, retain historical branch records read-only, hide branch configuration, and configure explicit channel/default phone countries.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/core.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `views/menus.xml`
- `views/views.xml`
