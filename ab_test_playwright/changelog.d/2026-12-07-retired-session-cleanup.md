Recent commit: 0687472d3613dbd2a372ae96ee7d191105773edc | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Import the standalone sales preparation tools and browser runner.

Current changes before commit:

- Remove the retired employee-session logout request and its unused token capture from the browser runner.
- Keep browser and browser-context cleanup in place.

Files changed:
- ab_test_playwright/sales_ui_runner.mjs
- ab_test_playwright/changelog.d/2026-12-07-retired-session-cleanup.md
