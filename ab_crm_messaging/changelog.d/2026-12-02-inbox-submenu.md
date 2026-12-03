# Inbox navigation

Latest committed baseline: e09bd2ca | Alhassan Hossny | 2026-12-01 | ab_crm_messaging/FIX: support scoped service setup and concurrent delivery

Current changes before commit:

- Move Messaging Accounts and Messaging Delivery under CRM / OMS → Inbox.
- Hide New in Messaging Accounts list/form views; delivery views already disable creation.
- Retain existing configuration/review controls, role restrictions and gateway permissions.

Files changed:

- `__manifest__.py`
- `views/views.xml`
- `changelog.d/2026-12-02-inbox-submenu.md`

Validation: isolated targeted upgrade passed; checked five submenu actions, ten
compiled list/form views, and the new Arabic submenu label. No automated test
files added for this XML-only presentation change.

Live callcenter upgrade and compiled-view/menu-payload checks passed.
