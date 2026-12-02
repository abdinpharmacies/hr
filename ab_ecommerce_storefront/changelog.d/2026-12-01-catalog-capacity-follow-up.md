# Catalog capacity follow-up

## Current changes before commit:

- Reduce catalog stock lookup work by sorting internal template queries by ID and resolving first variants without sorting by a name shared by every variant of the same template. Use the configured order if the variant model changes that field or its default ordering.
- Round grouped free stock using Odoo 19's configured Product Unit precision once per batch. Preserve native stock fallback contexts, warehouse and company scope, cart holds, and the caller's catalog order.
- Skip an unused category query in the storefront header and evaluate quick-add eligibility only for cards that can display the button.
- Load visible cards' category relations and translated names together using the shopper's recordset.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `views/homepage.xml`
- `views/layout.xml`
- `changelog.d/2026-12-01-catalog-capacity-follow-up.md`

## Recent relevant commit

### `04b751980e355301b70681f91dc01eebd4fbbf9f`

- Author: Mohamed Fawzy
- Date: 2026-12-01 12:39:15 +0200
- Original subject: `ab_ecommerce_storefront/PERF: reduce catalog stock quantity calculations`
- Calculate current free stock for catalog listings using grouped quants and retain native calculations when forecasts or stock extensions apply.

Files changed:

- `controllers/shop.py`
- `models/stock_availability.py`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-01-catalog-capacity.md`
