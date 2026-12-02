# Check shop stock when customers add items to the cart

## Current changes before commit:

- Stop checking stock while selecting products and rendering cards on `/shop`; keep the bounded pager and product order.
- Show products regardless of current stock and remove the availability filter that no longer changes the results.
- Keep stock validation in the cart, checkout and confirmation paths, and update catalog regression checks.

Files changed:

- `controllers/shop.py`
- `static/src/js/shop_filter_draft.js`
- `tests/test_catalog_cache.py`
- `views/browsing_history_templates.xml`
- `views/homepage.xml`
- `views/product.xml`
- `views/shop.xml`
- `views/storefront_offer_views.xml`
- `changelog.d/2026-12-02-shop-stock-on-cart.md`

## Recent relevant commit

### `04b751980e355301b70681f91dc01eebd4fbbf9f`

- Author: Mohamed Fawzy
- Date: 2026-12-01
- Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`
- Reduce repeated stock quantity calculations during catalog browsing.

Files changed:

- `changelog.d/2026-12-01-catalog-capacity.md`
- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
