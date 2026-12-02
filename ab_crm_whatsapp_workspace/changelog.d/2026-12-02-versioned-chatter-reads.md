# 19.0.1.9.2 — Versioned Sales Chatter reads

Developer: Alhassan Hossny

Previous relevant commit: 4b5e6457 | Alhassan Hossny | 2026-12-01 | ab_crm_whatsapp_workspace/FIX: share dispatch eligibility and exclude tests

Current changes before commit:

- Move legacy timestamp/contact-card mapping and channel capabilities into reusable batch serializers.
- Journal legacy history updates and return compact receipt statuses while preserving sending/template validation.
- Recheck visible reaction permissions, including the time window, on changes requests; omit unchanged permission patches.

Validation:

Targeted upgrade passed. Existing-record inbox/history/read and compact-response comparisons passed for all three providers. Focused access, cursor, lock and rollback checks passed. Source syntax and affected catalogs passed. No external test messages were sent. See `ab_crm_sales_workspace/READ_INDEX.md` for measured query counts, sample sizes and unobserved cases. Operator PyCharm restart and normal-server verification completed. Development-mode query targets and the inbox median target were missed; details are recorded in the report.

Files changed:
- `ab_crm_whatsapp_workspace/__manifest__.py`
- `ab_crm_whatsapp_workspace/changelog.d/2026-12-02-versioned-chatter-reads.md`
- `ab_crm_whatsapp_workspace/models/history.py`
- `ab_crm_whatsapp_workspace/models/workspace.py`
