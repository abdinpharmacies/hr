# Explain offers that need no additional selection

## Recent relevant commit

Commit: `f26237085e3932635a7ae889ac512768312060dd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: add collection discounts and linked carousel routing`

User-facing changes relevant to this update:

- Route collection offer choices through the product picker.

Files changed relevant to this update:

- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`

## Current changes before commit:

- Keep the existing already-qualified explanation beside the offer's action button instead of allowing it to scroll out of view.
- Hide selection hints and remove interactive hover styling when no additional products are required and product choices are disabled.
- Restore the selection summary and hints when additional choices become necessary.
- Extend browser regression assertions to verify visible animated icons and the explanation for disabled choices.
- Preserve quantity, pricing, cart and payment behavior; retain reduced-motion preferences and existing English/Arabic strings.

Files changed:

- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-offer-picker-ready-state.md`

Diagnostic evidence and validation:

- Live public asset inspection confirmed that the selection animation and reduced-motion guard are present in `web.assets_frontend_lazy.min.js` version `f35b246` and RTL CSS version `dbd36b5`; this does not establish an individual browser profile's cached version or preferences.
- Read-only public eligible-product requests for the displayed DEAR offer returned `offer_type=sheet`, `gift_slots=0` and no allocations for purchase quantities one and two. No products were added and no order was created. With no required selection, disabled choices intentionally do not trigger selection animations.
- Four isolated browser scenarios passed using the actual picker class, a synthetic fixture and compiled storefront CSS: Chrome 153 and Firefox 156, each with normal and reduced-motion settings. Normal motion verified six visibly animated icons and cleanup; reduced motion verified selection without decorative animation. All scenarios checked persistent ready-state explanations, hidden hints and restoration of selectable choices.
- Evidence: `/tmp/ab-picker-browser-result.json`. These checks do not inspect the user's Chrome/Brave profiles; Brave was not executed separately. REA tooling was unavailable, so shipped-asset observations used ordinary HTTP/file inspection, not REA evidence.
- JavaScript syntax, embedded Odoo browser-test JavaScript, Python test syntax, full SCSS compilation, both Arabic catalogs and diff whitespace checks pass. No customer-facing string was added.
- The full database-backed HttpCase was not rerun; no module upgrade, order mutation or server restart was performed.
