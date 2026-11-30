# Payment confirmation tracking reminder

## Recent relevant commit

Commit: `f8ad151c9e16d340d071d3662f8624b2908a3d43`
Author: Alhassan Hossny
Date: 2026-11-23
Original subject: `ab_ecommerce_storefront/fix: remove unsupported payment template attribute`

User-facing changes:

- Keep the payment status template compatible with Odoo 19.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`

## Current changes before commit:

- Show white text and icons on the payment status primary action, including hover, keyboard focus and pressed states.
- Remind customers to save their tracking number and use it with the checkout phone number to track the order later.
- Show the reminder only when an order tracking reference exists and the payment or order confirmation has not failed.
- Provide English source text and matching translations in both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-payment-tracking-reminder.md`

Validation:

- Parsed the XML and compiled the full storefront SCSS.
- Combined the inherited payment view and exported the updated module POT through Odoo 19 on `ecom19`, rolling back the view update.
- Checked both Arabic catalogs with `msgfmt --check-format`.
- Imported the payment view translations and checked the English and active `ar_001` view text in a rolled-back transaction; `ar` is inactive in this database.
- No full module upgrade or browser check was performed.
