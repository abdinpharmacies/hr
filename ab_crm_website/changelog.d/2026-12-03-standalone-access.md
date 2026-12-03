# 19.0.1.18.13 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: cce39992 | Alhassan Hossny | 2026-12-02 | ab_crm_website/PERF: isolate target updates and batch authorized inbox reads

Current changes before commit:

- Allow CRM/OMS staff to read website order and chat evidence without a staff-list mapping.
- Document the per-account website origin and test existing/new protected order URLs without hardcoding a production domain.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_website/security/ir.model.access.csv`
- `ab_crm_website/security/security.xml`
