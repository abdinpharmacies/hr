# Product offer preview layout

## Current changes before commit:

- Share the existing collection-card styles with product-page second-item offers so eligible products span the offer box in a horizontally scrollable row.
- Keep product previews at 96px, limit names to two lines, and retain the existing product links, offer details and action button.
- Preserve existing uncommitted offer-picker and payment changes in the stylesheet.

Files changed:

- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-product-offer-layout.md`

Validation:

- The original Arabic product-page HTML and stylesheet reproduce the reported failure: the eligible-product container occupies the 32px icon column.
- Headless Chromium passed 16 layout cases using the downloaded Arabic/English markup and stylesheets with the compiled shared styles: 320px, 375px, 768px and 1376px viewports, RTL/LTR, and both offer containers. Checks cover horizontal card placement, 96px card widths, two-line names, direction, page overflow, action containment, and expandable details. The second container is simulated by changing the container class on the captured markup.
- The original Arabic stylesheet reproduces the failure at all four tested widths. The English stylesheet fetched after the edit already contains the shared rule.
- Full SCSS compilation, both Arabic catalogs with `msgfmt --check-format`, and diff whitespace checks pass. No user-facing strings changed.
- Odoo successfully compiles the updated Arabic debug asset through its standard asset route. The regular Arabic page still references its cached stylesheet, which lacks the shared rule and requires an asset rebuild to display this correction.
- No database install/upgrade or service restart was performed for this CSS-only change. The trace helper lists only the two existing standalone operational scripts as unimported.
- Captured pages, CSS, the temporary browser harness, and result JSON are under `/tmp/ab_product_offer_layout_qa` and `/tmp/ab_product_offer_*`.

Commit: `f26237085e3932635a7ae889ac512768312060dd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: add collection discounts and linked carousel routing`

User-facing changes:

- Introduced collection-product cards; this correction applies their existing layout to the second-item offer container too.

Files changed:

- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
