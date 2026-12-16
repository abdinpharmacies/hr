# Ecommerce Monitoring

## Current changes before commit:

- Run a root-owned installed copy of the standalone log-reader from `/usr/local/lib/ab-monitor-log-reader` so `www-data` can execute it while `/opt/odoo19` retains its restricted permissions and Odoo cannot replace the helper executable. No database or UI strings changed.
- Reader path fix Files changed: `security/systemd/ab-monitor-log-reader@.service`, `README.md`, `changelog.d/current.md`.

- Add an administrator-only Website requests tab that reads one bounded, sanitized Nginx snapshot on foreground entry or manual refresh.
- Keep request filtering and pagination in browser memory, with no background reads, scheduled collection, PostgreSQL storage or retention changes.
- Isolate file access in a restricted, per-connection systemd helper; enforce website company, domain and database access before calling it.
- Translate the new screen and status messages in both Arabic catalogs and document optional host setup.

Files changed:

- README.md
- __manifest__.py
- changelog.d/current.md
- controllers/monitor.py
- i18n/ar.po
- i18n/ar_001.po
- security/systemd/ab-monitor-log-reader.socket
- security/systemd/ab-monitor-log-reader@.service
- security/systemd/odoo19-log-reader.conf
- services/__init__.py
- services/log_client.py
- services/log_reader.py
- static/src/dashboard.scss
- static/src/requests.js
- views/requests.xml

## 6e9ddc5715a0b4bb7339ecdb392611a737874a3b

Author: Mohamed Fawzy
Date: 2026-12-08T11:06:50+02:00
Original commit subject: ab_ecommerce_monitoring/IMP: add persistent operations journal and incident evidence

- Add a bilingual operations workspace with a searchable activity timeline, saved before/after measurements and current application checks.
- Retain operational events as company-isolated records that administrators can read and append, with editing/deletion denied by ACLs.
- Preserve the original worker, integration and monitoring-configuration routes and menu XML IDs.
- Add an Activity Log menu and native entry-management views without exposing infrastructure controls.
- Keep historical incident import and validation fixtures outside the runtime addon.

Files changed:

- README.md
- __manifest__.py
- changelog.d/current.md
- controllers/monitor.py
- i18n/ar.po
- i18n/ar_001.po
- models/__init__.py
- models/monitoring_event.py
- security/ir.model.access.csv
- security/record_rules.xml
- static/src/dashboard.scss
- views/dashboard.xml
- views/monitoring_event.xml

## a0679079c701b91ce947a72a3a6b20c6916c1abd

Author: Mohamed Fawzy
Date: 2026-12-07T11:00:49+02:00
Original commit subject: ab_ecommerce_monitoring/DOCS: record capacity planning assessment

- Record the capacity-planning assessment for Ecommerce Monitoring.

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
