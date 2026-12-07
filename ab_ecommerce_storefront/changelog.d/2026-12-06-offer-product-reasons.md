# Offer product rejection reasons — 2026-12-06

## Current changes before commit:

- Add a Problem Reason column beside each additional price-offer and product-group product, with a separate reason beside the primary product.
- Identify archived, sales-disabled, unsupported, repeated-primary, wrong-website and wrong-company products; explain insufficient current prices and name conflicting offers.
- Refresh reasons when unsaved offer terms or selections change, show eligible products explicitly, and retain selected archived products in the list so their rejection is visible.
- Reject invalid grouped selections through server validation with each affected product's name and reason, including direct ORM writes.
- Add the English source terms and matching Arabic translations in both catalogs, using a targeted Odoo POT export.
- Add focused pricing, rejection, authorization, company-isolation and Arabic browser checks in the development tests.

Files changed:

- `__manifest__.py` (offer-reason assets only)
- `models/storefront_offer.py`
- `views/storefront_offer_views.xml`
- `static/src/js/offer_product_issue.js`
- `static/src/xml/offer_product_issue.xml`
- `tests/test_storefront_offers.py`
- `i18n/ab_ecommerce_storefront.pot` (offer-reason terms only)
- `i18n/ar.po` (offer-reason terms only)
- `i18n/ar_001.po` (offer-reason terms only)
- `changelog.d/2026-12-06-offer-product-reasons.md`

## Recent relevant commit

Commit: `2ba93dce1ebb7446b89730b42673661a636e1249`
Author: Mohamed Fawzy
Date: 2026-12-02
Original subject: `ab_ecommerce_storefront/IMP: support grouped price offers and card text`

- Added grouped fixed-price and percentage offers, product selection and card presentation used by this change.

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

- Targeted scratch install/upgrade and 13 focused tests passed, including Arabic browser interaction and English/Arabic runtime labels.
- Both Arabic catalogs pass `msgfmt --check-format`; Python/XML/JS syntax, asset registration and diff checks pass.
- Scratch install needed pre-existing Arabic/legacy-record prerequisites. The browser test isolates an existing independent card-preview pricing error; production preview code is unchanged.
