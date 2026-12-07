# Preserve the entered fixed offer price — 2026-12-07

## Current changes before commit:

- Keep the employee's entered fixed final price when additional offer products are added or removed, including removal of the last additional product.
- Limit the original-price reset onchange to the primary product, pricelist and website; retain the initial empty price and all existing positive/reduced-price validation.
- Add form coverage for new and saved offers, rejected cheaper products, unsaved price edits and generated pricing rules. Extend the Arabic browser test to verify price preservation when removing products.
- No user-facing source strings changed; both Arabic catalogs remain applicable.

Files changed:

- `models/storefront_offer.py` (onchange trigger only)
- `tests/test_storefront_offers.py` (fixed-price preservation checks)
- `changelog.d/2026-12-07-preserve-fixed-offer-price.md`

## Recent relevant commit

Commit: `2ba93dce1ebb7446b89730b42673661a636e1249`
Author: Mohamed Fawzy
Date: 2026-12-02
Original subject: `ab_ecommerce_storefront/IMP: support grouped price offers and card text`

- Introduced grouped price offer editing and the fixed-price reset behavior corrected here.

Files changed:

- `changelog.d/2026-12-02-grouped-price-offers.md`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/offer_order_policy.py`
- `models/storefront_offer.py`
- `models/website.py`
- `static/src/scss/storefront.scss`
- `tests/test_storefront_offers.py`
- `views/homepage.xml`
- `views/product.xml`
- `views/storefront_offer_views.xml`

## Validation

- Targeted scratch upgrade and 16 tests passed, including new/saved form flows and two Arabic browser tests.
- Verified price preservation on addition, removal and last-product removal, with invalid-price and permission checks preserved.
- Python syntax, diff checks and both Arabic catalog format checks passed; no user-facing text changed.
