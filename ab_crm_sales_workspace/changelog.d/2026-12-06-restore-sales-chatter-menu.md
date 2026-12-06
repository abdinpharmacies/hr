# 19.0.1.44.20 — Restore Sales Chatter beside POS

Developer: Alhassan Hossny

Previous relevant commit: 50369024 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/Perf:add the saved replies model under Inbox in crm/oms

Current changes before commit:

- Restore the existing Sales Chatter menu to its original Sales parent beside POS, retaining its XML ID, action and sequence.
- Preserve CRM Staff permissions, employee PIN authentication and the standalone-access changes.
- Keep Saved replies under CRM / OMS → Inbox and update the navigation documentation.
- Increment the module version; no UI strings changed.

Validation:

- Targeted upgrade passed on isolated `crm_saved_replies_validation_20261206`, with no HTTP, ports 5069/5072 and zero workers/cron threads.
- Runtime assertions passed for the shared POS/Sales Chatter parent and sequence, retained action and CRM Staff group, and unchanged Saved replies parent.
- No errors or critical entries in `/tmp/crm-chatter-menu-upgrade.log`; checks recorded in `/tmp/verify-crm-chatter-menu.py`.
- No live database upgrade or user-process restart. XML parsing and diff whitespace checks passed.

Files changed:
- `ab_crm_sales_workspace/views/views.xml`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/STANDALONE_ACCESS.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-restore-sales-chatter-menu.md`
