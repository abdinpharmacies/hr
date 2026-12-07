# Keep offer pricing compatible with catalog templates

## Current changes before commit:

- Fix the homepage/catalog crash when a grouped fixed-price offer receives a product template rather than a variant.
- Read the base list price through Odoo's native price computation in both the grouped-price cap and order allocation paths, retaining unit and currency conversion.
- Preserve the product's base price and the separately configured temporary offer price. Disabling the offer returns catalog pricing to the base price.
- Add regression coverage for templates and variants, a later base-price decrease, unchanged stored base/offer prices and disabling/reactivating the offer.
- No user-facing strings, security configuration, stored fields, external integrations or inventory writes change.

Files changed:

- `models/storefront_offer.py` (grouped-price base calculation only)
- `models/offer_order_policy.py`
- `tests/test_storefront_offers.py` (two pricing regressions and fields import)
- `changelog.d/2026-12-07-template-offer-pricing.md`

## Recent relevant commit

Commit: `2ba93dce1ebb7446b89730b42673661a636e1249`
Author: Mohamed Fawzy
Date: 2026-12-02 14:14:33 +0200
Original subject: `ab_ecommerce_storefront/IMP: support grouped price offers and card text`

- Introduced grouped fixed-price offers and the variant-only price access corrected here.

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

- Reproduced the template AttributeError in both new pricing tests before changing runtime code. The first test attempt lacked website scope; the corrected reproduction is retained separately.
- Targeted upgrade and final offer suite on `scratch_ab_homepage_price_20261207`, with HTTP 5469/gevent 5472, workers/cron disabled: **92 tests, 0 failures, 0 errors**. Includes two Arabic browser tests and existing direct authorization/company checks.
- Final log: `/tmp/ab_homepage_price_validation/verified.log`. The expected duplicate-redemption constraint test emits a SQL error inside its caught savepoint; it is not a test or registry failure.
- Both Arabic catalogs pass format checks; no source string changed. Python syntax and whitespace checks pass.
- The operational local database was not upgraded and its Odoo process was not restarted for validation. The running local process needs to reload Python to receive this correction.
