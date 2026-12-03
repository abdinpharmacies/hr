# 19.0.1.44.18 — Standalone CRM access

Developer: Alhassan Hossny

Previous relevant commit: 18f8298e | Alhassan Hossny | 2026-12-03 | ab_crm_sales_workspace/FIX: allow messaging before sales configuration

Current changes before commit:

- Allow CRM/OMS Staff and Manager access to Chatter under CRM/OMS; retain Sales Operations Agent compatibility through its existing implied group.
- Keep employee PIN, throttling, session expiry and live permission checks; remove Call Center and POS prerequisites from messaging.
- Remove intake replica/store fields and runtime dependencies. Preserve the legacy stored replica column through a bounded production upgrade migration.
- Derive sales stores from browser/employee sales access, departments and employee store restrictions; require store selection for multi-store lookups and retain POS session/employee checks.
- Translate changed prompts in both Arabic catalogs and add standalone authorization regressions.

Validation:

Targeted isolated upgrade and 19 focused tests passed with zero failures/errors. English/Arabic login text and CRM-only menu visibility passed. Channels and cron remained disabled. See `ab_crm_sales_workspace/STANDALONE_ACCESS.md` for evidence and rollout limits.

Files changed:
- `ab_crm_sales_workspace/STANDALONE_ACCESS.md`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-03-standalone-access.md`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/migrations/19.0.1.44.18/pre-preserve-intake.py`
- `ab_crm_sales_workspace/models/directory.py`
- `ab_crm_sales_workspace/models/pos_handoff.py`
- `ab_crm_sales_workspace/models/session.py`
- `ab_crm_sales_workspace/models/telegram_setup.py`
- `ab_crm_sales_workspace/models/workspace.py`
- `ab_crm_sales_workspace/security/ir.model.access.csv`
- `ab_crm_sales_workspace/security/record_rules.xml`
- `ab_crm_sales_workspace/views/branch_location.xml`
- `ab_crm_sales_workspace/views/views.xml`
