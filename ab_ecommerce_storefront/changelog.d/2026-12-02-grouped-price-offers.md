# Grouped price offers — 2026-12-02

## Current changes before commit:

- Let one Before / After Price offer select several sale products and choose one discount percentage or one fixed final price for all of them.
- Keep each product as its own store card, with image links to other products in the offer and a compact count for additional products.
- Reprice draft carts when grouped offer terms change, reject overlapping and invalid selections, and prevent a fixed offer from raising a product's price after its base price falls.
- Leave the fixed final price empty when offer products or pricelist change, show the primary product's current price in the form, and name any product whose current price is already at or below the proposed offer price.
- Add focused pricing, cart, validation, and direct-access tests; translate new interface and validation text into both Arabic catalogs.

Files changed:

- `models/storefront_offer.py`
- `models/offer_order_policy.py`
- `models/website.py`
- `static/src/scss/storefront.scss`
- `views/storefront_offer_views.xml`
- `views/homepage.xml`
- `views/product.xml`
- `tests/test_storefront_offers.py`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-02-grouped-price-offers.md`

## Recent relevant commit

Commit: `d15b0b15`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/IMP: apply spreadsheet offers without loyalty programs`

- Added direct pricing for imported grouped offers and the one-offer-per-order policy on which the grouped price behavior builds.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-11-30-direct-sheet-offers.md`
- `controllers/second_item_offer.py`
- `data/direct_sheet_offer.xml`
- `data/storefront_loyalty_offers.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/direct_sheet_offer.py`
- `models/offer_draft.py`
- `models/offer_order_policy.py`
- `models/sale_order.py`
- `models/storefront_offer.py`
- `models/website.py`
- `tests/test_offer_sheet_import.py`
- `tests/test_sheet_promotion.py`
- `wizard/offer_sheet.py`
