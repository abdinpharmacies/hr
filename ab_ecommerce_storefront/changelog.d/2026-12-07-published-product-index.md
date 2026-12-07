# Published product lookup index — 2026-12-07

## Current changes before commit:

- Add a partial covering index for active, published, saleable products with native service tracking. Cover website, company and product identifiers used by repeated category visibility queries.
- Keep existing queries, record rules, publication behavior, live prices, stock operations, storefront markup and translations unchanged.
- Manage the index through Odoo 19's native model declaration and targeted module upgrades. No production DDL, deployment, worker/resource change or service restart has been performed.

Files changed:

- `models/catalog_cache.py`
- `changelog.d/2026-12-07-published-product-index.md`

## Validation

- Targeted upgrade passed on a neutralized local snapshot, with a copied filestore, on separate validation ports. All 34 existing catalog tests passed, including publication invalidation, website/user isolation, portal wishlist ownership, live prices and language handling.
- PostgreSQL selected `Index Only Scan` for the product lookup. A representative explicit publication query with the normal record rule decreased from approximately 60–74 ms to 31–32 ms in local EXPLAIN ANALYZE runs; this is diagnostic evidence, not a production latency guarantee.
- Initial fresh-cursor category benchmarks improved about 21% in both languages. A separate transactional comparison verified byte-identical complete HTML for shop/category/product pages with and without the index in both languages. Shopper capacity has not been remeasured.
- Clean installation is not verified: after resolving an existing Arabic-language prerequisite through the test CLI, installation failed at the unchanged demo-dependent `loyalty_program_ewallet_topup` reference in `data/storefront_loyalty_offers.xml:38`, which tries to create an unnamed loyalty program when the referenced demo record is absent. The index change does not modify loyalty data or fix this separate installation defect.
- No user-facing strings changed. Both Arabic catalogs passed `msgfmt --check-format`.

## Recent relevant commit

Commit: `b55a5de6c4443c79e0669991ddffa00fea080bf3`
Author: Mohamed Fawzy
Date: 2026-12-02 14:10:36 +0200
Original subject: `ab_ecommerce_storefront/PERF: accelerate catalog browsing and price filtering`

- Introduced the catalog architecture and caching paths whose repeated category queries are optimized here.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-01-catalog-architecture.md`
- `changelog.d/2026-12-01-catalog-capacity-follow-up.md`
- `changelog.d/2026-12-01-category-query-cost.md`
- `changelog.d/2026-12-02-category-lazy-pagination-price.md`
- `controllers/catalog.py`
- `controllers/shop.py`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/cart_hold.py`
- `models/catalog_cache.py`
- `models/sale_order.py`
- `models/stock_availability.py`
- `models/website.py`
- `static/src/js/price_range_guard.js`
- `static/src/js/price_range_lazy.js`
- `tests/test_catalog_cache.py`
- `tests/test_stock_availability.py`
- `views/homepage.xml`
- `views/layout.xml`
- `views/shop.xml`
