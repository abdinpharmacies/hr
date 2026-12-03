# 19.0.1.12.6 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: 431d6a18 | Alhassan Hossny | 2026-12-03 | ab_crm_messaging/IMP: group messaging controls under inbox

Current changes before commit:

- Authorize dedicated service users by assigned account, provider identity and company; retain account isolation without a staff list.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_messaging/__manifest__.py`
- `ab_crm_messaging/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_messaging/models/messaging.py`
- `ab_crm_messaging/security/record_rules.xml`
