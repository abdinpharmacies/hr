# Offer picker motion and scroll

## Current changes before commit:

- Restore the original six gift/sparkle icons when selecting a group-offer product. Remove them on deselection or animation completion, and respect reduced-motion preferences.
- Preserve the footer space and previous quoted amounts while recalculating savings. Keep the action disabled until the current quote succeeds, and ignore stale responses.
- Focus clicked product cards without scrolling their container. Update existing cards in place when changing a choice.
- Apply the existing reusable `ab-storefront-scroll-region` class to the choices area and reserve the scrollbar gutter. Do not change shared scrollbar styles.
- Extend the existing browser regression with animation, shared-scrollbar, footer-height, scroll-position and unchanged-card checks.

Files changed:

- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-offer-savings-preview.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-offer-picker-scroll-motion.md`

Validation:

- Local Chromium executes the actual component and compiled module styles with mocked item/preview RPC responses, Arabic translations and RTL, at 375x812, 812x375 and 1280x900. No Odoo/database connection is used.
- The pre-change snapshot reproduces a 36px upward scroll jump in all three viewports. After the change, the scroll position and footer height remain unchanged during pending/successful previews, rapid changes with out-of-order responses, failed previews and recovery.
- All three updated browser cases pass: six decorative icons, automatic cleanup at animation completion, removal of the previous selection's burst, reduced-motion selection, persistent monetary savings, disabled pending/failed confirmation, unchanged product nodes, focus without scrolling, shared 12px scrollbar and no horizontal overflow.
- Evidence: `/tmp/ab_offer_scroll_qa/before-report.json`, `/tmp/ab_offer_scroll_qa/after-report.json`; fixture builder and runner are in the same temporary directory.
- JavaScript syntax, Python parsing, complete SCSS compilation, both Arabic catalog format checks and diff whitespace checks pass. This follow-up introduces no user-facing source strings.
- The updated database-backed HttpCase was not rerun for this frontend-only follow-up. No running-store upgrade, process restart, database write or Git commit was performed.

Commit: `f26237085e3932635a7ae889ac512768312060dd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: add collection discounts and linked carousel routing`

User-facing changes:

- Extend the group-offer picker with restored selection motion and stable scrolling.

Files changed:

- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
