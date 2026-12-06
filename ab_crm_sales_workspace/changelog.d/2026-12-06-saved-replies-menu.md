# 19.0.1.44.19 — Saved replies under Inbox

Developer: Alhassan Hossny

Previous relevant commit: cbf26042 | Alhassan Hossny | 2026-12-03 | ab_crm_sales_workspace/FIX: enable standalone Chatter and retire intake mapping

Current changes before commit:

- Expose the existing saved-reply model through CRM / OMS → Inbox → Saved replies for managers and system administrators.
- Add list, form and search views with branch/company/language fields, body search, grouping and archived-record filtering.
- Preserve existing permissions, archive-only maintenance and chatter insertion/filtering behavior; do not seed reply records.
- Add the view and menu references to both Arabic catalogs and increment the module version.

Validation:

- Targeted module upgrade passed on `crm_saved_replies_validation_20261206`, cloned from the existing synthetic `crm_standalone_final_20261203` database.
- Runtime assertions passed for Inbox parent/action linkage and all three views in `en_US` and `ar_001`, including translated menu/action names and form placeholder.
- Existing staff read-only and manager/admin read/write/create ACLs verified, with unlink denied for all three.
- XML RelaxNG validation, both catalogs' gettext format checks and diff whitespace checks passed.
- Generic `ar` is not installed in the validation database; its catalog was checked statically. No browser layout check was performed.
- No live database upgrade, process restart, reply import or customer message. Upgrade used stop-after-init, ports 5069/5072 and zero workers/cron threads.
- Evidence: `/tmp/crm-saved-replies-upgrade.log`, `/tmp/crm-saved-replies-check.log`, `/tmp/check-saved-replies.py`, `/tmp/crm-saved-replies.pot`.

Files changed:
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/views/saved_reply.xml`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/README.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-saved-replies-menu.md`
