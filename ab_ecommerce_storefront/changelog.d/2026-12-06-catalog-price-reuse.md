# Catalog price reuse — 2026-12-06

## Current changes before commit:

- Reuse prices and offer details already calculated for discount/today filtering when the native shop pipeline prices the displayed subset.
- Limit reuse to the inherited catalog preparation call. Separate exact product/website environments, pricelists and fiscal positions; remove the map in `finally`, and copy nested values so callers cannot mutate later results.
- Preserve full-result filtering, product order, pagination, prices, offer membership, stock checks and public/company visibility. Subsequent requests calculate fresh prices.
- Add regression coverage for populated discount pages in English and Arabic, full/partial equivalence, price changes between requests, distinct pricelists, caller mutation and exception cleanup.
- Change no source UI strings, translations, schema, permissions, external integrations or inventory/price business operations.

Files changed:

- `controllers/catalog.py`
- `models/product_template.py`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-price-reuse.md`

## Validation

- Targeted module upgrade completed on `scratch_storefront_prices_20261206`, an isolated clone of local `ecom19` with a separate filestore. After correcting two fixture setup issues, the final suite passed **31 tests, zero failures and zero errors**. It includes existing public visibility, company isolation and portal permission checks. No production upgrade was performed for validation.
- Sequential read-only controller measurements, after tests had finished, reduced full discount requests from **385 to 268 queries** and partial requests from **377 to 260**. Catalog queries stayed at 73 full / 75 partial. Three uninstrumented full requests per language had discount medians **0.684 to 0.565 seconds** in English and **0.691 to 0.572 seconds** in Arabic. Full and partial grid hashes matched exactly in both languages.
- Function profiles confirm one core price calculation and one offer-detail calculation instead of two, with sold-out checks reduced from 34 to 17 on the measured discount page. SQL, periodic and QWeb profiles were stored in files with `Profiler(db=None)`; instrumented times are not used as latency evidence.
- HTTP comparisons used three workers, five clients, a 12-second timeout and 0.85-second think time. The initial 30-second comparison improved discount median but worsened p95 (0.918 to 1.103 seconds). Two 60-second comparisons, including reversed version order, improved discount p95 from 0.977 to 0.846 seconds and from 0.930 to 0.776 seconds. All samples are retained. Pooled discount results across 254 baseline and 268 optimized responses are median **0.771 to 0.655 seconds** and p95 **0.944 to 0.846 seconds**, approximately 15% and 10% better. Pooled regular-catalog p95 is effectively unchanged at 0.488 seconds. Ordered products, prices, static-fragment keys, filters, pagination and language matched across versions in every window. These local comparisons are not production capacity measurements.
- Both `ar.po` and `ar_001.po` passed `msgfmt --check-format`. No translatable source string changed; runtime Arabic and English grids were checked in the comparison. Changed Python files parse and `git diff --check` passes. Existing standalone `tools/` scripts remain intentionally unimported. No module linter is configured.
- This is a Python-only deployment; production needs a service restart, with no schema change or module upgrade. No database backup or full restore point is claimed for this code-only change.

## Recent relevant commit

Commit: `50956691db9e86b1517ba8f7f03db42059f999dc`
Author: Mohamed Fawzy
Date: 2026-12-06 11:14:51 +0200
Original subject: `ab_ecommerce_storefront/PERF: skip unrelated offer stock checks`

- Avoided availability checks for grouped offers unrelated to the requested products. This follow-up removes repeated computation for relevant products within one catalog operation.

Files changed:

- `models/website.py`
- `tests/test_sheet_promotion.py`
- `changelog.d/2026-12-06-catalog-offer-performance.md`
