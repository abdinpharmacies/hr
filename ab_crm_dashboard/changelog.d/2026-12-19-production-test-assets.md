# CRM Dashboard production baseline

98c70b27 | Alhassan Hossny | 2026-12-19 | ab_crm_dashboard/feat: add CRM overview and channel health dashboard

- Add the CRM overview and channel connection health display.
- Add Dashboard views, translations, and a scheduled connection check.

Files changed:
- ab_crm_dashboard/__init__.py
- ab_crm_dashboard/__manifest__.py
- ab_crm_dashboard/data/channel_health_cron.xml
- ab_crm_dashboard/i18n/ar.po
- ab_crm_dashboard/i18n/ar_001.po
- ab_crm_dashboard/models/__init__.py
- ab_crm_dashboard/models/channel_health.py
- ab_crm_dashboard/models/dashboard.py
- ab_crm_dashboard/static/src/dashboard.js
- ab_crm_dashboard/static/src/dashboard.scss
- ab_crm_dashboard/static/src/dashboard.xml
- ab_crm_dashboard/views/menus.xml

Current changes before commit:
- Remove a unit-test asset reference whose test file is absent from the production addon.

Files changed:
- ab_crm_dashboard/__manifest__.py
- ab_crm_dashboard/changelog.d/2026-12-19-production-test-assets.md
