# 19.0.1.1.0 — Channel connection health

Developer: Alhassan Hossny

Previous relevant commit: 9c9d0e44 | Alhassan Hossny | 2026-12-03 | ab_crm_dashboard/FIX: allow CRM staff access without sales roles

Current changes before commit:

- Add account-scoped connection, sending, receiving, queued/in-progress and last-check cards to Overview.
- Store sanitized diagnostics in restricted account fields; refresh active accounts every 15 minutes using a scheduled action and the account's company context.
- Allow scoped CRM managers/administrators to test configured connections manually; staff reporting reads cached results without network requests.
- Validate service/account identity, bound HTTP responses and timeouts, disable redirects/proxy environment and never expose connection credentials.
- Report missing configuration, offline/unready services, diagnostic errors, stale results and aged queues distinctly. Old gateways do not produce a false sending-ready result.
- Add English/Arabic labels, responsive cards and safe asynchronous manual-test behavior.

Validation:

- Isolated upgrade on `crm_saved_replies_validation_20261206`: 16 Odoo tests, zero failures/errors, including access isolation, diagnostics failures, cache behavior, multi-company cron and aged outgoing queues.
- Frontend service tests passed for manual checks, duplicate clicks, failure retention, filter changes, unmount and refresh serialization.
- Backend JS/XML/CSS assets compiled for LTR/RTL; both Arabic webclient payloads contain the new labels; both catalogs pass gettext checks.
- Evidence: `/tmp/crm-dashboard-health-release-tests.log`, `/tmp/crm-dashboard-health-assets.log`, `/tmp/crm-dashboard-health.pot`.
- The synthetic clone has an unrelated missing attachment file; no full-browser visual or live gateway/provider verification is claimed.
- Validation used temporary ports 5069/5072, zero workers/cron threads and stopped after initialization. No production changes.

Deployment:

- Upgrade this addon and deploy gateway 1.9.0 diagnostics through the normal channel runtime release workflow.
- Configure existing account Service URL/Connection Key and enable normal Odoo cron workers.
- Older gateways remain compatible but show unverified capabilities. No real test messages are sent.

Files changed:
- `ab_crm_dashboard/__manifest__.py`
- `ab_crm_dashboard/models/__init__.py`
- `ab_crm_dashboard/models/channel_health.py`
- `ab_crm_dashboard/data/channel_health_cron.xml`
- `ab_crm_dashboard/static/src/dashboard.js`
- `ab_crm_dashboard/static/src/dashboard.xml`
- `ab_crm_dashboard/static/src/dashboard.scss`
- `ab_crm_dashboard/i18n/ar.po`
- `ab_crm_dashboard/i18n/ar_001.po`
- `ab_crm_dashboard/tests/test_dashboard.py`
- `ab_crm_dashboard/tests/test_health_frontend.cjs`
- `ab_crm_dashboard/README.md`
- `ab_crm_dashboard/changelog.d/2026-12-06-channel-health.md`
