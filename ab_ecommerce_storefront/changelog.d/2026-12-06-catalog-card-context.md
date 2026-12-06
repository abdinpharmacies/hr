# Catalog card wishlist context — 2026-12-06

## Current changes before commit:

- Prepare wishlist variant membership once for the displayed catalog products, then share it across product cards. Keep the native wishlist lookup, owner/website/publication checks and normal-user environment.
- Preserve standalone card rendering when shared catalog context is absent, including the empty-wishlist case.
- Keep membership local to one response; wishlist changes remain visible on subsequent full and partial requests. Preserve prices, product order, filters, pagination, fragment keys and Arabic/English output.
- Add regression coverage for nonempty guest wishlists, partial navigation, freshness, portal owner and website isolation, unpublished products, denied direct reads and standalone fallback.
- Add no shared cache, schema, permissions, stock or price write, external database operation or user-facing string.

Files changed:

- `controllers/shop.py`
- `views/shop.xml`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-card-context.md`

## Validation

- Dedicated local clone `scratch_storefront_cards_20261206`, separate filestore and ports 5069/5072, with cron and integration queue processing disabled. No production change or load test.
- Full controller rendering calls native wishlist resolution 22 → 2 times. With five wishlisted products, wishlist queries decrease 23 → 4. Full catalog query counts decrease 96 → 77 for a guest with a nonempty wishlist and 102 → 83 for an authenticated customer. Empty-guest catalog queries remain 73.
- Populated full discount query counts decrease 293 → 274 for the nonempty guest and 299 → 280 for the authenticated customer; empty-guest queries remain 268.
- All 72 full/partial English/Arabic comparisons preserve exact grid hashes, ordered products, fragment keys, wishlist buttons and scope.
- Targeted module upgrade and final selected suite pass: 0 failures, 0 errors of 32 tests. An initial assertion included whitespace outside the grid; it was corrected to compare the grid without its outer tail before the successful rerun.
- Both Arabic catalogs pass `msgfmt --check-format`. No user-facing source string changes; existing runtime language checks pass. Python AST, XML parsing and diff checks pass. Existing standalone `tools/` scripts remain intentionally unimported.
- SQL, periodic, QWeb and separate function profiles, uninstrumented measurements and HTTP comparison evidence are retained in `outputs/performance/catalog-card-context-20261206/`. This is local optimization evidence, not a new production capacity limit.
- Two HTTP comparisons in opposite version order passed content checks for all 820 measured responses (407 before / 413 after). Pooled catalog medians with nonempty wishlists improve about 10%; p95 results are mixed, including worse portal and guest-discount tails, under changing host CPU. No consistent tail-latency or production capacity improvement is claimed.
- Removed the dedicated scratch database, copied filestore, dump and credential-bearing temporary configurations after validation.
- Production publication has not been performed. This Python/XML change requires a targeted module upgrade and normal service restart when released; fresh installation and browser interaction/tours were not exercised.

## Recent relevant commit

Commit: `d83d0d5ce36d5600903f2315e5bb3a61156316e8`
Author: Mohamed Fawzy
Date: 2026-12-06 11:42:12 +0200
Original subject: `ab_ecommerce_storefront/PERF: reuse catalog prices within each request`

- Reused prices and offer results within one catalog preparation, removing repeated work for displayed discount products.

Files changed:

- `controllers/catalog.py`
- `models/product_template.py`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-06-catalog-price-reuse.md`
