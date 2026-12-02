# Catalog availability and checkout performance

## Current changes before commit:

- Resolve catalog stock eligibility from an ORM-scoped PostgreSQL query, including first variants, free stock, E-Plus visibility and active cart holds. Keep final unit rounding in Odoo and retain the existing route behavior for special stock contexts.
- Reuse published category roots from the storefront's website, language and user-scoped navigation data. Rebuild the existing cache on catalog changes.
- Skip repeated writes to a signed-in customer's cart history flag after their first addition.
- Verify that the native asynchronous sale email setting leaves checkout confirmation and inventory reservation synchronous and queues the correct store email template.
- Retain the preceding reductions in catalog sorting, rounding and duplicate card and header work.

Validation:

- Targeted Odoo upgrade on the isolated clone passed 48 tests with zero failures or errors.
- Verified exact availability and order for 17,736 catalog results in English and Arabic. Native free quantities matched across 32,685 variants.
- The 50-shopper plateau completed with zero HTTP errors and 6.748s p95 on shared cores. The 5s latency threshold remains unmet.

Files changed:

- `controllers/shop.py`
- `models/cart_hold.py`
- `models/catalog_cache.py`
- `models/sale_order.py`
- `models/stock_availability.py`
- `models/website.py`
- `tests/test_catalog_cache.py`
- `tests/test_checkout_reservation.py`
- `tests/test_stock_availability.py`
- `views/homepage.xml`
- `views/layout.xml`
- `changelog.d/2026-12-01-catalog-architecture.md`
- `changelog.d/2026-12-01-catalog-capacity-follow-up.md`

## Recent relevant commit

### `04b751980e355301b70681f91dc01eebd4fbbf9f`

- Author: Mohamed Fawzy
- Date: 2026-12-01 12:39:15 +0200
- Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`
- Share native warehouse scoping and use the current free stock calculation for standard catalog requests.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-01-catalog-capacity.md`
