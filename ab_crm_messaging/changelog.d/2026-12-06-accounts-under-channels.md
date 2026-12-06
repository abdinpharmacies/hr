# 19.0.1.12.7 — Messaging Accounts under Channels

Developer: Alhassan Hossny

Previous relevant commit: 88f6cbee | Alhassan Hossny | 2026-12-03 | ab_crm_messaging/FIX: authorize service accounts without staff-list membership

Current changes before commit:

- Move the existing Messaging Accounts menu from Inbox to CRM / OMS → Channels, preserving its action, XML ID and manager permissions.
- Add a Channel list submenu pointing to the existing channel action so channel records remain accessible.
- Keep Messaging Delivery under Inbox; translate the new submenu in both Arabic catalogs.

Validation:

- Targeted isolated upgrade passed on `crm_saved_replies_validation_20261206` with no HTTP, ports 5069/5072 and zero workers/cron threads.
- Runtime parent/action/access assertions and English/Arabic submenu checks; both catalogs checked with gettext and Odoo translation export.
- Evidence: `/tmp/crm-messaging-menu-upgrade.log`, `/tmp/check-messaging-menu.py`, `/tmp/crm-messaging-menu.pot`.
- No production changes or live service restart.

Files changed:
- `ab_crm_messaging/views/views.xml`
- `ab_crm_messaging/__manifest__.py`
- `ab_crm_messaging/i18n/ar.po`
- `ab_crm_messaging/i18n/ar_001.po`
- `ab_crm_messaging/changelog.d/2026-12-06-accounts-under-channels.md`
