# Catalog grid rendering — 2026-12-06

## Current changes before commit:

- Capture the existing native grid only in the module-owned partial-page QWeb template. Decorate that grid directly without parsing the discarded surrounding response. Keep the original full-page rendering, parsing and serialization path.
- Skip the discarded desktop sidebar, mobile offcanvas, hero, history rail and search modal in the module-owned partial-page template. Retain native setup values, product grid, live commerce data and pager.
- Keep canonical fragment hashing and the current browser protocol. For partial responses, only grid HTML is parsed for metadata and known-fragment omission; browser code, cache keys, response scope and private/no-store behavior are preserved.
- Keep markup trusted only after normal QWeb escaping. Add regression coverage for escaping product names and attributes, restoring duplicate static fragments, avoiding discarded filter/navigation work, and safe reload fallback when capture metadata is unavailable.
- Preserve the wishlist optimization committed as `04f40ccc`. Existing order-overview and monitoring work is separate.
- Add no source UI string, XML ID, route, sudo, dependency, shared cache, schema, index, stock/price write or external database operation.

Files changed:

- `controllers/catalog.py`
- `views/catalog.xml`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-grid-render.md`

## Validation

- Upgraded the dedicated local clone `scratch_storefront_render_20261206` on alternate ports 5069/5072, with cron and root integration queue processing disabled. Exact frozen baseline templates include the previous wishlist optimization, avoiding a mixed comparison.
- Final targeted suite: 0 failures and 0 errors of 36 tests. New assertions were corrected for repeated identical hashes and Odoo’s Response facade; the final suite also checks escaped full/partial content and safe reload fallback. The entire selected suite reran successfully.
- Reject the initial full-page capture experiment after repeated full-page p95 regressions without a median improvement; retain its evidence separately and restore the original shared full-page template.
- Real Chrome validation: 0 failures and 0 errors of 2 browser tests. Pagination, history/back navigation, cache restoration, live commerce refresh, selected quantities and restarted interactions pass.
- All 180 paired full/partial/cache-hit responses preserve exact grid hashes, product order, prices, wishlist state, scope and static keys across English/Arabic and empty/nonempty guest/portal sessions. Warm partial responses save three SQL queries; full response query counts are unchanged.
- Before/after SQL, periodic, QWeb and separate function profiles plus uninstrumented timings and bounded HTTP evidence are recorded in `outputs/performance/catalog-grid-render-20261206/`. Shared-host timing variation limits causal conclusions from individual windows.
- Both Arabic catalogs pass `msgfmt --check-format`; there are no new user-facing strings. Runtime language, Python AST, XML and diff checks pass. The two existing standalone `tools/` scripts remain intentionally unimported.
- Both opposite-order final HTTP runs pass all content checks: 886 measured responses (434 baseline / 452 final). Pooled partial catalog medians improve about 20% and partial discount medians about 9–14%; all four pooled partial p95 groups improve. Full catalog p95 remains worse in this local measurement despite its original code path being retained; no full-page latency or production capacity improvement is claimed.
- Removed the dedicated scratch database, copied filestore, dump, sessions and credential-bearing temporary configurations after validation.
- No fresh install, website editor authoring, production deployment or live capacity test was run. Release requires a normal service restart for Python and a targeted `ab_ecommerce_storefront` upgrade for XML. No production archive was created; development tests and artifacts must remain excluded from runtime packaging.

## Recent relevant commit

Commit: `04f40ccc6ac9aa0c7eb637700dc4345f28062b2f`
Author: Mohamed Fawzy
Date: 2026-12-06 14:16:22 +0200
Original subject: `ab_ecommerce_storefront/PERF: prepare wishlist membership once per catalog request`

- Prepared wishlist membership once per catalog response, preserving owner, website and publication filtering. The partial-render optimization retains these live request values.

Files changed:

- `controllers/shop.py`
- `views/shop.xml`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-card-context.md`
