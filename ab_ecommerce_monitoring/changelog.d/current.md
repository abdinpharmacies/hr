# Ecommerce Monitoring

## Current changes before commit:

- Used the `capacity-planning-and-load-testing` skill on 2026-11-30 to assess the load-testing approach for Ecommerce Monitoring.

Files changed:

- changelog.d/current.md

## b50e174dbd74e63edab60221e6764320fecb54d5

Author: Mohamed Fawzy
Date: 2026-11-30T12:31:52+02:00
Original commit subject: ab_ecommerce_monitoring/ADD: unify Odoo monitoring and expose protected operational metrics

- Group both installed monitoring applications and retain their original records and menus.
- Expose protected multiprocess metrics and cached, read-only operational aggregates.
- Add administrator views for worker identity, queue and integration evidence in English and Arabic.

Files changed:

- __init__.py
- __manifest__.py
- business.py
- changelog.d/current.md
- controllers/__init__.py
- controllers/monitor.py
- i18n/ar.po
- i18n/ar_001.po
- metrics.py
- models/__init__.py
- models/ir_http.py
- static/src/browser.js
- views/monitor.xml
