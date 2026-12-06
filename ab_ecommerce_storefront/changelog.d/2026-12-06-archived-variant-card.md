# Archived product variant cards — 2026-12-06

## Current changes before commit:

- Treat an archived resolved product variant as unavailable before checking stock or offering quick purchase in the storefront card.
- Prevent an active published template with no active variant from reaching `_is_sold_out()` on an empty recordset through recommendation quick-add rendering.
- Add an English/Arabic regression that reproduces this native archival state and checks both the unavailable card and native public-user rejection by server cart authorization.
- Preserve prices, stock quantities, product activity, permissions, schema, XML IDs and user-facing strings. Do not change the dependency module's stock methods or concurrent barcode/offer work.

Files changed:

- `views/homepage.xml`
- `tests/test_stock_availability.py`
- `changelog.d/2026-12-06-archived-variant-card.md`

## Validation

- The initial regression reproduced `Expected singleton: product.product()` through the same template quick-add and custom stock methods as the production deployment report. Clearing fixture ORM caches simulates a new request after archiving a variant; no production data was edited.
- Combined scratch validation passed 38 selected tests without failures/errors. Final verification passed three tests without failures/errors: two real Chrome catalog tests and the updated archived-variant regression with server authorization checks.
- Forty paired controller grids and 711 measured local HTTP responses preserved active-product content, prices, ordering, languages, pagination, wishlist state and cached-fragment restoration. Shared-host latency was mixed; no production-capacity improvement is claimed.
- XML/Python parsing, both Arabic msgfmt checks and git diff --check passed. No new UI string requires translation. Scratch DB, copied filestore, dump, frozen addon copies and temporary credential-bearing configs were cleaned up.
- No fresh installation, checkout/payment or complete production product-page audit was performed. This fixes the reproduced card path, not every possible empty-recordset caller. Publication requires a targeted storefront upgrade to apply the template.

## Recent relevant commit

Commit: `b46770c3674c0b07ad8e561459a7223fbb7945a2`
Author: Mohamed Fawzy
Date: 2026-12-02 15:26:12 +0200
Original subject: `ab_ecommerce_storefront/PERF: defer catalog stock checks until cart`

- Deferred catalog-card stock checks while preserving checks on other card callers and cart operations.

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
