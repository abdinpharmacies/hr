# Publication stock reasons in offer product rows — 2026-12-07

## Current changes before commit:

- Show the actual publication stock rejection beside each product in a product-group offer, including inactive drafts, instead of reporting those products as eligible.
- Share the stock-reason calculation with the existing publication warning, preserving its product list, whole-unit thresholds and group-size checks.
- Use the existing company/warehouse stock calculation, including cart holds and configured E-Plus snapshot/display caps. Check company and product scope before the stock read.
- Update diagnostics when selected products or the qualifying group size change; keep stock checks out of the save-time product configuration constraint so inactive drafts remain editable.
- Translate the two new messages in both Arabic catalogs and add real-stock, cart-hold, company-scope, publication and Arabic browser checks.

Files changed:

- `models/stock_availability.py`
- `models/storefront_offer.py`
- `tests/test_offer_sheet_import.py`
- `tests/test_storefront_offers.py`
- `i18n/ab_ecommerce_storefront.pot` (stock-reason terms)
- `i18n/ar.po` (stock-reason terms)
- `i18n/ar_001.po` (stock-reason terms)
- `changelog.d/2026-12-07-offer-stock-reasons.md`

## Recent relevant commit

Commit: `504850af3a875c445e9349de28f45c34bfde8881`
Author: Mohamed Fawzy
Date: 2026-12-02
Original subject: `ab_ecommerce_storefront/IMP: preview offer cards and clarify stock warnings`

- Made stock publication warnings list unavailable products separately; this change exposes the same rejection in the product rows.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-02-offer-card-preview.md`
- `changelog.d/2026-12-02-offer-stock-warning.md`
- `controllers/__init__.py`
- `controllers/offer_card_preview.py`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/stock_availability.py`
- `static/src/js/offer_card_preview.js`
- `static/src/scss/offer_card_preview.scss`
- `static/src/xml/offer_card_preview.xml`
- `tests/test_offer_sheet_import.py`
- `views/storefront_offer_views.xml`

## Validation

- Targeted upgrade and 21 focused tests passed on an isolated scratch clone, including two Arabic browser tests and direct authorization/company checks.
- Verified actual stock and cart holds, matching publication rejection, and live group-size diagnostics before saving.
- Both Arabic catalogs pass `msgfmt --check-format`; Python syntax and diff checks pass. No operational database upgrade or service restart.
