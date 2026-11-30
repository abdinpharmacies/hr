## afa852d6 · Mohamed Fawzy · 2026-10-20

ab_navigation_performance/ADD: introduce storefront speed monitor

- Introduced local browser navigation recording and before/after comparison.

Files changed: manifest, package and controller initializers, controllers/monitor.py, views/{menus,monitor}.xml, static frontend assets and icon, Arabic catalogs and changelog.d/2026-10-18-speed-monitor.md.

## Current changes before commit:

- Classify new samples using bounded page classes. Match controlled visits using a browser-local keyed fingerprint.
- Display phase time windows and empirical percentiles. Exclude telemetry requests and sanitize path and fingerprint fields on JSON export.

Files changed:

- changelog.d/current.md
- static/src/js/core.js
- static/src/js/collector.js
- static/src/js/requests.js
- static/src/js/monitor.js
