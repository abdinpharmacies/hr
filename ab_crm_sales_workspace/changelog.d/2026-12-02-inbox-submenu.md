# Inbox navigation

Latest committed baseline: 55b51a06 | Alhassan Hossny | 2026-12-02 | ab_crm_sales_workspace/PERF: add versioned reads and bounded target maintenance

Current changes before commit:

- Move Chatter Action Log under CRM / OMS → Inbox.
- Keep its existing manager/admin visibility and create-disabled views.
- Preserve Sales Chatter and the earlier dashboard navigation changes.

Files changed:

- `__manifest__.py`
- `views/views.xml`
- `changelog.d/2026-12-02-inbox-submenu.md`

Validation: isolated targeted upgrade passed; checked five submenu actions, ten
compiled list/form views, and the new Arabic submenu label. No automated test
files added for this XML-only presentation change.

Live callcenter upgrade and compiled-view/menu-payload checks passed.
