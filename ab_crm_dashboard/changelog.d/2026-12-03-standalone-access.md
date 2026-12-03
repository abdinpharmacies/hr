# 19.0.1.0.2 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: 8733ae3d | Alhassan Hossny | 2026-12-03 | ab_crm_dashboard/ADD: introduce scoped crm overview and activity details

Current changes before commit:

- Allow CRM/OMS staff to open Overview without the Sales Operations Agent or Call Center role.
- Update company-isolation and service-account regressions and translate the access message in both Arabic catalogs.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_dashboard/__manifest__.py`
- `ab_crm_dashboard/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_dashboard/i18n/ar.po`
- `ab_crm_dashboard/i18n/ar_001.po`
- `ab_crm_dashboard/models/dashboard.py`
- `ab_crm_dashboard/tests/test_dashboard.py`
- `ab_crm_dashboard/views/menus.xml`
