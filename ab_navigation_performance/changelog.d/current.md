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

## e7a55f3d · Mohamed Fawzy · 2026-12-16

Original commit subject: ab_navigation_performance/FIX: exclude editor previews from navigation tracking

- Hide the speed-monitor launcher on editor previews and prevent collectors in embedded frames.

Files changed:

- `static/src/js/collector.js`
- `views/monitor.xml`
- `changelog.d/current.md`

## Current changes before commit:

- Replace the preview-route generator expression with direct path comparisons. The deployed QWeb compiler rewrites generator variables to a forbidden internal name and otherwise rejects the shared website layout with HTTP 500.
- Preserve the same exclusions, including language-prefixed preview paths; no source strings changed.

Files changed:

- `views/monitor.xml`
- `changelog.d/current.md`
