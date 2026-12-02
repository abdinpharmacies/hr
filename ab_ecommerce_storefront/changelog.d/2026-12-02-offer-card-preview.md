# Storefront offer card preview

Commit: `c2f8cd62`
Author: Mohamed Fawzy
Date: 2026-12-01
Original subject: `ab_ecommerce_storefront/REM: remove default gift card and wallet programs`

User-facing changes:

- Remove default gift card and wallet programs from storefront offer setup.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-01-remove-gift-wallet.md`
- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`

## Current changes before commit:

- Show the customer-facing product card in the Storefront Offer form with the same QWeb template and frontend styles used by the website.
- Show the card layout before a product is selected, with placeholders for its image, name and price.
- Allow employees to edit offer text directly on the preview card and immediately sync it to the form fields; editing the badge also updates the offer name.
- Show additional eligible products for a product group promotion in a full list selector with search and pagination.
- Let editors change the card badge, group-offer summary, offer description and button text directly in the preview and sync those edits to the form.
- Translate the new form fields, placeholders and preview messages in both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/controllers/__init__.py`
- `ab_ecommerce_storefront/controllers/offer_card_preview.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/static/src/js/offer_card_preview.js`
- `ab_ecommerce_storefront/static/src/xml/offer_card_preview.xml`
- `ab_ecommerce_storefront/static/src/scss/offer_card_preview.scss`
- `ab_ecommerce_storefront/views/storefront_offer_views.xml`
- `ab_ecommerce_storefront/changelog.d/2026-12-02-offer-card-preview.md`
