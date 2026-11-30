# Payment method illustrations

## Recent relevant commit

Commit: `f8ad151c9e16d340d071d3662f8624b2908a3d43`
Author: Alhassan Hossny
Date: 2026-11-23
Original subject: `ab_ecommerce_storefront/fix: remove unsupported payment template attribute`

User-facing changes:

- Keep the payment status view compatible with Odoo 19.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`

## Current changes before commit:

- Replace the main payment glyph with a method-specific inline SVG illustration.
- Show a courier, customer, banknote and parcel for cash on delivery, with a handover animation on hover.
- Show distinct terminal/card, bank-transfer and digital-payment scenes for the corresponding method types.
- Resolve card brands through Odoo's primary payment method and use the digital-payment scene for other methods, including the enabled demo provider.
- Keep confirmed, pending and failed status badges separate from the payment-method artwork; cash-on-delivery confirmation uses a check badge without claiming an online payment was collected.
- Respect reduced-motion settings and preserve the excluded progress and next-step sections.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-payment-method-illustrations.md`

Validation:

- Parsed XML, compiled the full storefront SCSS and checked whitespace.
- Loaded both affected QWeb templates through Odoo's XML converter and rendered all four SVG variants in a rolled-back transaction on `ecom19`; no orders or payment transactions were changed.
- Checked six method-selection cases, including card brands and cash-on-delivery precedence, and rendered all four scenes with the payment caption in `en_US` and `ar_001`.
- Rendered and visually inspected a standalone SVG gallery.
- No customer-facing text was added; both Arabic catalogs pass `msgfmt --check-format`.
- The new QWeb template requires a targeted module update before it appears on the running site; no module upgrade or server restart was performed.
