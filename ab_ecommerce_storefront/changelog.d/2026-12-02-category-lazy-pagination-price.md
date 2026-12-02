# Bound shop counts and cache the price range

## Current changes before commit:

- Scan only the ordered products needed to fill the current unfiltered page and three following pages, plus one product proving continuation; advance the pager label from `5+` on page 1 to `8+` on page 4.
- Show the native price filter immediately, reusing its range and histogram for one hour within each Odoo worker and storefront context.
- Keep filtered results on the existing calculation path; expire and recalculate the cached unfiltered range on the first request after one hour.
- Verify both shop routes, cache reuse and expiry, and Arabic filter text on a separate Odoo 19 test database.

Files changed:

- `__manifest__.py`
- `controllers/catalog.py`
- `controllers/shop.py`
- `models/website.py`
- `views/shop.xml`
- `static/src/js/price_range_lazy.js`
- `static/src/js/price_range_guard.js`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `i18n/ab_ecommerce_storefront.pot`
- `tests/test_catalog_cache.py`
- `changelog.d/2026-12-02-category-lazy-pagination-price.md`

## Recent relevant commit

### `04b751980e355301b70681f91dc01eebd4fbbf9f`

- Author: Mohamed Fawzy
- Date: 2026-12-01
- Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`
- Reduce repeated stock quantity calculations during catalog browsing.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-01-catalog-capacity.md`
