## afa852d6 · Mohamed Fawzy · 2026-10-20

ab_navigation_performance/ADD: introduce storefront speed monitor

- Introduced local browser navigation recording and before/after comparison.

Files changed: manifest, package and controller initializers, controllers/monitor.py, views/{menus,monitor}.xml, static frontend assets and icon, Arabic catalogs and changelog.d/2026-10-18-speed-monitor.md.

## 6192fb67 · Mohamed Fawzy · 2026-11-30

ab_navigation_performance/IMP: compare private navigation samples with time ranges and percentiles

- Add bounded page classes, private browser fingerprints, phase time windows and percentile comparisons.
- Exclude telemetry requests and sanitize exported navigation samples.

Files changed:

- `changelog.d/current.md`
- `static/src/js/core.js`
- `static/src/js/collector.js`
- `static/src/js/requests.js`
- `static/src/js/monitor.js`

## Current changes before commit:

- Hide the speed-monitor launcher on editor preview routes, catalog preview requests and iframe responses.
- Remove the launcher and stop collector initialization in embedded frames, including cached preview markup.
- Keep monitoring available on directly opened website pages, including published editor-created pages.
- No user-facing strings changed; both Arabic catalogs remain applicable.

Files changed:

- `changelog.d/current.md`
- `views/monitor.xml`
- `static/src/js/collector.js`
