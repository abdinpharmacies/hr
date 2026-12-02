# 19.0.1.44.13 — Versioned Sales Chatter reads

Developer: Alhassan Hossny

Previous relevant commit: e0c05c78 | Alhassan Hossny | 2026-12-01 | ab_crm_sales_workspace/FIX: coalesce inbox refresh and render committed replies

Current changes before commit:

- Add internal target summaries and a per-target transactional change journal with seven-day retention and bounded backfill.
- Add versioned inbox/open/history/changes and compact reply responses; batch page unread counts and preserve legacy fallbacks.
- Share message/header serializers, refresh status and permission patches, and preserve navigation, drafts, scroll and session guards.
- Add scoped derived-model access rules, request-local authorization caching and Arabic labels in both catalogs.
- Preserve the existing uncommitted stream-unread optimization and its original changelog.

Validation:

Targeted upgrade passed. Existing-record inbox/history/read and compact-response comparisons passed for all three providers. Focused access, cursor, lock and rollback checks passed. Source syntax and affected catalogs passed. No external test messages were sent. See `ab_crm_sales_workspace/READ_INDEX.md` for measured query counts, sample sizes and unobserved cases. Operator PyCharm restart and normal-server verification completed. Development-mode query targets and the inbox median target were missed; details are recorded in the report.

Files changed:
- `ab_crm_sales_workspace/READ_INDEX.md`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-01-chatter-refresh-cost.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-02-versioned-chatter-reads.md`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/models/__init__.py`
- `ab_crm_sales_workspace/models/read_index.py`
- `ab_crm_sales_workspace/models/request_cache.py`
- `ab_crm_sales_workspace/models/workspace.py`
- `ab_crm_sales_workspace/security/ir.model.access.csv`
- `ab_crm_sales_workspace/security/record_rules.xml`
- `ab_crm_sales_workspace/static/src/chat_controls.js`
- `ab_crm_sales_workspace/static/src/session_service.js`
- `ab_crm_sales_workspace/static/src/workspace.js`
