# 19.0.1.1.2 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: e3bbd362 | Alhassan Hossny | 2026-12-03 | ab_crm_core/IMP: organize conversations and messages under inbox

Current changes before commit:

- Use module ACLs and company isolation instead of Authorized Staff membership; remove its configuration control and active field definition.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_core/__manifest__.py`
- `ab_crm_core/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_core/models/core.py`
- `ab_crm_core/security/record_rules.xml`
- `ab_crm_core/views/views.xml`
