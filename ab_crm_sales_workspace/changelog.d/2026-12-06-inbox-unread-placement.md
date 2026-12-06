# 19.0.1.44.28 — Unread badges below inbox channel icons

Developer: Alhassan Hossny

Previous relevant commit: d13591a4 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: show header phone only below name

Current changes before commit:

- Move unread badges below the channel icons in each inbox conversation.
- Keep the customer name and preview together in the flexible text column, with icons and wrapping badges in an independent column. Unread badges do not insert a blank row between the name and last message in LTR or RTL layouts.
- Preserve unread counts, channel tooltips, selection and disabled behavior; increment the addon patch version. No translation strings changed.

Validation:

- All three workspace template extensions applied and SCSS compiled.
- 432 rendered browser cases passed, including badge placement below icons, a fixed name-to-preview gap, narrow layouts, English/Arabic names, overflow, selection and disabled behavior.
- Isolated local upgrade succeeded at version `19.0.1.44.28`; backend LTR/RTL assets compiled successfully.
- Logs: `/tmp/crm-inbox-unread-upgrade.log` and `/tmp/crm-inbox-unread-compact-assets.log`.
- Changes remain local; no production deployment performed.

Files changed:
- `ab_crm_sales_workspace/static/src/workspace.xml`
- `ab_crm_sales_workspace/static/src/workspace.scss`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-inbox-unread-placement.md`
