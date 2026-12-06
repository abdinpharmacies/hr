# Catalog offer performance — 2026-12-06

## Current changes before commit:

- Skip stock and offer-allocation checks for grouped offers when none of their products belongs to the requested product set.
- Keep every eligible member of a relevant offer available to its product card, including members outside the displayed page. Preserve existing prices, ordering, pagination, stock checks and company/website selection for those offers.
- Add regression coverage for both spreadsheet and mix-and-match groups, including an anonymous website user.
- Change no user-facing strings, translations, schema, permissions or shared cache behavior. Existing image-management work in this working tree is separate.

Files changed:

- `models/website.py`
- `tests/test_sheet_promotion.py`
- `changelog.d/2026-12-06-catalog-offer-performance.md`

## Validation

- Odoo 19 SQL, periodic and QWeb collectors plus a separate function profile ran on the isolated local database `scratch_storefront_perf_20261206`, cloned from local `ecom19`. Profiling results were saved outside the database. No production profiler or load test was enabled.
- Warm catalog controller requests decreased from 221 to 73 SQL queries. Three uninstrumented requests per language had median duration 0.444 to 0.297 seconds in English and 0.480 to 0.295 seconds in Arabic. The catalog grid hashes matched exactly before/after for full and partial responses in both languages.
- Discount requests contained 20 actual products. Their query count remained 385 for full responses and 377 for partial responses; no direct discount-path speed improvement is claimed.
- HTTP comparison used the same local database, three HTTP workers, five browsing clients, a 12-second timeout, 0.85-second think time and a 30-second measured window per version. All workers were warmed concurrently. Catalog median decreased from 0.520 to 0.373 seconds and p95 from 0.659 to 0.496 seconds (50/52 completed catalog samples). Discount median was 0.774/0.782 seconds and p95 0.887/0.875 seconds (48/50 samples). Every response passed content checks. Prices, ordered products, static-fragment keys, filter text and pagination matched in English and Arabic. These short local comparisons do not establish production capacity or a maximum shopper count.
- Read-only `EXPLAIN` followed by bounded `EXPLAIN ANALYZE` on the three slowest observed catalog SELECTs measured approximately 25–28 ms each. No index or database-schema change was made.
- Targeted module upgrade completed on the scratch database. After correcting the new test fixtures, the final test run passed 30 tests with zero failures and zero errors. Coverage includes full/partial catalog equivalence, live prices, filtering, pagination, grouped offers, public product visibility, portal restrictions and company isolation.
- Both Arabic catalogs passed `msgfmt --check-format`. No new or changed user-facing source string requires translation. Python AST parsing and `git diff --check` passed. The source-loading check reports only two existing standalone `tools/` scripts, which intentionally are not imported.
- Existing warnings concern unrelated manifest metadata, view accessibility/class selectors, translation loading and legacy model metadata. Publication of this Python-only change needs the normal service restart; no production module upgrade or schema change is required.

## Recent relevant commit

Commit: `2ba93dce1ebb7446b89730b42673661a636e1249`
Author: Mohamed Fawzy
Date: 2026-12-02 14:14:33 +0200
Original subject: `ab_ecommerce_storefront/IMP: support grouped price offers and card text`

- Added grouped price-offer cards and configurable offer text to the display path measured here.

Files changed:

- `models/offer_order_policy.py`
- `models/storefront_offer.py`
- `models/website.py`
- `static/src/scss/storefront.scss`
- `views/homepage.xml`
- `views/product.xml`
- `views/storefront_offer_views.xml`
- `tests/test_storefront_offers.py`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-02-grouped-price-offers.md`
