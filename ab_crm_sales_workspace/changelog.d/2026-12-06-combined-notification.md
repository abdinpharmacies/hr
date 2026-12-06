# 19.0.1.44.22 — One notification across channels and orders

Developer: Alhassan Hossny

Previous relevant commit: 32127650 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: restore legacy administrator chatter login

Current changes before commit:

- Combine authorized conversation and website-order notification targets into one sticky popup showing the total unread messages and order updates.
- Deduplicate target keys, retain server unread totals across pagination, and use stable newest-first ordering.
- Show one Open button targeting the newest item with its existing conversation/order routing.
- Preserve session/company scoping, targeted snapshot refresh, dismissal without acknowledgement, and logout cleanup.
- Add English/Arabic notification wording in both catalogs and update the documented behavior.

Validation:

- Executed the actual notification service with mocked Odoo services: cross-channel aggregation, pagination without double-counting, partial refresh, single target-aware Open, dismissal/new arrivals, zero-unread cleanup and employee-session isolation passed.
- Regression script: `tests/test_notification_summary.cjs` (local development only; ignored and excluded from runtime delivery).
- Targeted upgrade passed on isolated `crm_saved_replies_validation_20261206`; no live process restart or production changes.
- Both Arabic catalogs passed gettext checks; both webclient translation payloads contain the translated summary with its count placeholder.
- Exported translation template: `/tmp/crm-notification-summary.pot`; upgrade log: `/tmp/crm-notification-summary-upgrade.log`.
- No real provider sends or full browser visual validation were performed.

Files changed:
- `ab_crm_sales_workspace/static/src/session_service.js`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/i18n/ar.po`
- `ab_crm_sales_workspace/i18n/ar_001.po`
- `ab_crm_sales_workspace/README.md`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-combined-notification.md`
- `ab_crm_sales_workspace/tests/test_notification_summary.cjs` (local development only)
