# Reduce the cost of category and discount requests

## Current changes before commit:

- Classify visible catalog products once before matching E-Plus snapshots, warehouse stock, and active reservations.
- Batch the native free-quantity computation for variants selected by Odoo for the current page. Keep the existing per-product availability and checkout checks.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `changelog.d/2026-12-01-category-query-cost.md`

## Recent relevant commit

### `04b751980e355301b70681f91dc01eebd4fbbf9f`

- Author: Mohamed Fawzy
- Date: 2026-12-01
- Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`
- Limit standard storefront stock checks to the current free quantity.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-01-catalog-capacity.md`
