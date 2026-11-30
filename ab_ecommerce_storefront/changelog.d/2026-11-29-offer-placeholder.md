# Offer thumbnail placeholder

## Recent relevant commit

Commit: `f8ad151c9e16d340d071d3662f8624b2908a3d43`
Author: Alhassan Hossny
Date: 2026-11-23
Original subject: `ab_ecommerce_storefront/fix: remove unsupported payment template attribute`

User-facing changes:

- Keep the portal payment view compatible with Odoo 19.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`

## Current changes before commit:

- Show a gift-and-discount SVG placeholder for offer reward lines without an image in the portal order summary.
- Preserve uploaded product images, allowing future offer/company images to replace the fallback automatically.
- Keep the standard missing-image placeholder for ordinary product lines.
- Keep the existing line name as image alternative text and retain the reserved 56px thumbnail dimensions.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`
- `ab_ecommerce_storefront/static/src/img/offer-placeholder.svg`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-offer-placeholder.md`

Validation:

- Parsed the XML and SVG, checked whitespace and visually inspected a rendered 128px preview.
- Eight Odoo QWeb renders passed on `ecom19`: reward/ordinary lines, with/without uploaded images, in `en_US` and `ar_001`; no database records were changed.
- No customer-facing strings were added; both Arabic catalogs pass `msgfmt --check-format`.
- The portal template change requires a targeted module update; no module upgrade or server restart was performed.
