# 19.0.1.9.4 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: 73b38c39 | Alhassan Hossny | 2026-12-02 | ab_crm_whatsapp_workspace/PERF: project versioned reads and scope receipt updates

Current changes before commit:

- Remove obsolete staff-list provisioning and record-rule dependencies while preserving service users and account/company mapping.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_whatsapp_workspace/__manifest__.py`
- `ab_crm_whatsapp_workspace/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_whatsapp_workspace/models/account.py`
- `ab_crm_whatsapp_workspace/security/record_rules.xml`
