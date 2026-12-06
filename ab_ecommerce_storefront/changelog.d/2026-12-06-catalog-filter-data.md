# Catalog filter data — 2026-12-06

## Current changes before commit:

- Prepare catalog brand rows only when the template displays them. Full desktop/mobile filters calculate the original list once; partial pagination avoids two unused queries.
- Preserve product visibility, filtered brand membership and order, language and per-request freshness without adding a shared cache or new elevated reads.
- Add checks for unused partial-response work, full/partial content equivalence, brand renaming and publication changes in English and Arabic.
- Keep concurrent barcode, offer and monitoring work outside this change.

Files changed:

- `controllers/shop.py`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-filter-data.md`

## Validation

- The initial targeted scratch-only upgrade and 37 selected tests passed with zero failures/errors. Combined validation with the separately released archived-card correction passed 38 selected tests, two Chrome tests and a final archived-card recheck.
- Forty paired controller grids match exactly in both languages. Full SQL stays 73/268 for catalog/populated discounts; partial SQL decreases 62 to 60 and 257 to 255. All 711 local measured HTTP responses pass content checks, including full sidebar text and cached-fragment restoration.
- Sequential after timings were slower across all cases; forward/reverse HTTP results were mixed under saturated shared-host CPU. No reliable latency or production-capacity improvement is established. Brand preparation cost approximately 5–6 ms/two queries; shared caching was not justified.
- Existing category caching, prices, stock operations, permissions, schema and UI strings are unchanged. Both Arabic catalogs pass msgfmt; Python AST and git diff --check pass. No new translations are required.
- Dedicated scratch databases/files/configurations were cleaned up; the user's servers were preserved. Local results are in outputs/performance/catalog-filter-data-20261206. No fresh install, checkout/payment or production capacity claim is made by these local checks.
- Python publication requires a normal service restart. No module upgrade is required for this performance change alone.

## Recent relevant commits

Commit: `04f40ccc6ac9aa0c7eb637700dc4345f28062b2f`
Author: Mohamed Fawzy
Date: 2026-12-06 14:16:22 +0200
Original subject: `ab_ecommerce_storefront/PERF: prepare wishlist membership once per catalog request`

- Prepared wishlist membership once for displayed catalog cards.

Files changed:

- `controllers/shop.py`
- `views/shop.xml`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-card-context.md`
