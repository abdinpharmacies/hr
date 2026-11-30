# Product card alignment and asynchronous scroll stability

## Current changes before commit:

- Isolate offer badge text direction so English offer names and Arabic currency suffixes keep their natural reading order.
- Restore automatic space above product purchase controls so prices and action buttons align at the bottom of equal-height cards.
- Preserve the current viewport position when recently viewed products finish loading, including error responses, and when catalog results refresh without pagination.
- Keep explicit pagination scrolling unchanged.

Files changed:

- `ab_ecommerce_storefront/views/homepage.xml`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/static/src/js/browsing_history.js`
- `ab_ecommerce_storefront/static/src/js/catalog_navigation.js`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-card-alignment-scroll.md`

Validation:

- JavaScript syntax checks passed for both changed scripts; QWeb XML parsed and the storefront SCSS compiled successfully.
- Two isolated JavaScript checks passed: successful and failed late history responses preserve the user's latest scroll position after loading-state layout changes.
- No user-facing strings changed; existing English and both Arabic catalogs remain applicable.
- Live browser reproduction, responsive visual verification and a database-backed module upgrade were not performed. The reported idle-page jump remains an unconfirmed runtime diagnosis; asynchronous DOM replacement is a candidate addressed by this change.

## Recent relevant commit

Commit: `8ff9372023d8c9925c47ee6084410a8d374c8cad`
Author: Mohamed Fawzy
Date: 2026-11-30
Original commit subject: `ab_ecommerce_storefront/FIX: allow repeated upgrades after deleting legacy offers`

- Allow repeated module upgrades after deleting legacy offers.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-11-30-repeat-upgrade.md`
- `ab_ecommerce_storefront/data/storefront_loyalty_offers.xml`
