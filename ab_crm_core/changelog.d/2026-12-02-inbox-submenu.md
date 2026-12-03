# Inbox navigation

Latest committed baseline: fef9a7c8 | Alhassan Hossny | 2026-11-11 | ab_crm_core/docs: record inbox navigation update

Current changes before commit:

- Turn Inbox into a submenu while retaining its original conversation action under Conversations.
- Move Messages and Notes into the Inbox submenu.
- Hide New in conversation and message list/form views without changing ORM permissions.
- Preserve both Arabic catalogs and map the existing Conversations translation to the new submenu.

Files changed:

- `__manifest__.py`
- `views/menus.xml`
- `views/views.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-02-inbox-submenu.md`

Validation: isolated targeted upgrade passed; checked five submenu actions, ten
compiled list/form views, and the new Arabic submenu label. No automated test
files added for this XML-only presentation change.

Live callcenter upgrade and compiled-view/menu-payload checks passed.
