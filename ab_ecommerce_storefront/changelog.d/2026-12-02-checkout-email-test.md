# Checkout confirmation email test

## Current changes before commit:

- Verify that Odoo's asynchronous email setting queues the storefront confirmation email while order confirmation and stock reservation complete synchronously.

Files changed:

- `tests/test_checkout_reservation.py`
- `changelog.d/2026-12-02-checkout-email-test.md`

## Recent relevant commit

Commit: `504850af3a875c445e9349de28f45c34bfde8881`
Author: Mohamed Fawzy
Date: 2026-12-02T14:15:37+02:00
Original commit subject: `ab_ecommerce_storefront/IMP: preview offer cards and clarify stock warnings`

- Added editable offer card previews and clearer stock warnings for offer publication.

Files changed:

- `controllers/offer_card_preview.py`
- `models/stock_availability.py`
- `static/src/js/offer_card_preview.js`
- `views/storefront_offer_views.xml`
