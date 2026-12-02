# 19.0.1.18.11 — Versioned Sales Chatter reads

Developer: Alhassan Hossny

Previous relevant commit: 1504940c | Alhassan Hossny | 2026-12-01 | ab_crm_website/FIX: reduce chat contention and batch inbox reads

Current changes before commit:

- Extend summaries with order/support identities, canonical aliases, identity ownership and legacy event references.
- Batch selected-page unread values and preserve target closure, history, reply restrictions and submission identifiers.
- Invalidate affected targets on orders, support sessions, legacy events and canonical-owner changes.
- Translate new internal labels in both Arabic catalogs; preserve existing uncommitted target-row optimizations.

Validation:

Targeted upgrade passed. Existing-record inbox/history/read and compact-response comparisons passed for all three providers. Focused access, cursor, lock and rollback checks passed. Source syntax and affected catalogs passed. No external test messages were sent. See `ab_crm_sales_workspace/READ_INDEX.md` for measured query counts, sample sizes and unobserved cases. Operator PyCharm restart and normal-server verification completed. Development-mode query targets and the inbox median target were missed; details are recorded in the report.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/changelog.d/2026-12-01-chatter-refresh-cost.md`
- `ab_crm_website/changelog.d/2026-12-02-versioned-chatter-reads.md`
- `ab_crm_website/i18n/ar.po`
- `ab_crm_website/i18n/ar_001.po`
- `ab_crm_website/models/__init__.py`
- `ab_crm_website/models/read_index.py`
- `ab_crm_website/models/targets.py`
