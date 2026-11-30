# Interactive offer selection

## Current changes before commit:

- Show eligible products as selectable tiles, with two columns on small screens and three on wider screens. Place alternative products before the starting product on each page and retain the option to add the same product.
- Replace quantity sliders with tap-to-select controls and quantity buttons. Announce selection progress, preserve choices while searching and prevent extra selections once the required quantity is reached.
- For single-item choices, hide quantity controls and let a click anywhere in the card's selection button choose the product. Clicking another product switches the choice directly; clicking the selected product retains the choice. Show a green outline, soft background and checkmark.
- Briefly animate six decorative gift/sparkle icons around a newly selected product. Remove them when the animation finishes or the selection changes, keep them out of the accessibility tree and pointer handling, and skip them when reduced motion is requested.
- Reveal quantity controls only for selected products when multiple additional items are required, preserving repeated-unit and mixed-product choices.
- Use contextual Arabic actions: choose the remaining items, then “يلا نضيف العرض للسلة”. Explain when the existing cart and purchase quantity already qualify instead of displaying `0 / 0`.
- Keep the action footer separate from scrolling products. Retain keyboard focus indicators, labelled controls, reduced-motion support and bottom safe-area spacing.
- Show a concise quantity/discount or fixed-price summary on catalog cards and product pages. Move the full conditions into an expandable Offer details disclosure, including inside the picker.
- Use the existing storefront placeholder for products without images and handle failed picker images.
- Preserve the existing cart, eligibility, pricing and company/website validation. Maintain English source strings and both Arabic catalogs without replacing unrelated entries.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-interactive-offer-picker.md`
- `ab_ecommerce_storefront/controllers/second_item_offer.py`
- `ab_ecommerce_storefront/models/website.py`
- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/views/homepage.xml`
- `ab_ecommerce_storefront/views/product.xml`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

Validation:

- Fresh isolated database `scratch_offer_picker_20261129`, HTTP/gevent 5769/5772, workers and cron disabled. No running-store database clone or upgrade.
- Targeted upgrade and 20 tests passed with zero failures/errors. Coverage includes group pricing and fixed-price summaries, direct foreign-product rejection, company isolation, public product visibility and the real mobile picker/cart flow at 375×812.
- Browser assertions cover two-column tiles, collapsed/expandable conditions, quantity limits, search persistence, separate footer geometry, Arabic translation delivery and the already-qualified state.
- A further Chromium run passed with actual Arabic picker text and RTL layout at 375×812, 812×375 and 1280×900, including column counts, footer bounds and no dialog overflow.
- Selection/animation follow-up: a fresh isolated install completed with three targeted tests passing and zero failures/errors. The Chromium flow checks hidden single-choice steppers, outline/checkmark/pressed states, one-click switching, retained selection on repeat clicks, six decorative icons, animation cleanup, the reduced-motion branch, search persistence, Arabic responsive layout and repeated/mixed multi-item choices. The business/foreign-product and company-isolation tests also passed. Log: `/tmp/ab_offer_picker_qa/select_animation_final.log`.
- The selection/animation follow-up adds no UI strings. Existing selection labels remain translated in both Arabic catalogs; both catalogs pass `msgfmt --check-format`, and JavaScript/Python syntax, SCSS compilation and diff hygiene checks pass.
- Runtime summaries differ correctly under `en_US` and `ar_001`, including the fixed EGP 190 offer.
- The temporary database and its filestore were removed after validation; logs and runtime evidence remain under `/tmp/ab_offer_picker_qa`.
- Both Arabic catalogs pass `msgfmt --check-format`. XML/Python parsing, JavaScript syntax, SCSS compilation and `git diff --check` pass.
- Existing warnings concern duplicate contact Company labels, unrelated checkout/portal XPath selectors and an old testimonial translation occurrence. The trace helper reports only the two existing standalone operational scripts as unimported.
- Evidence: `/tmp/ab_offer_picker_qa/verified_tests.log`, `/tmp/ab_offer_picker_qa/responsive_tests.log`, `/tmp/ab_offer_picker_qa/runtime.json` and the task-scoped translation export `/tmp/ab_offer_picker_qa/storefront.pot`.
- No production package, commit, running-store upgrade or service restart was performed. Interactive browser tooling was unavailable; layout assertions ran through Odoo's Chromium test framework.

Commit: `f89fbaf81f159393444c89b0e5c9757c3c5025a4`
Author: Mohamed Fawzy
Date: 2026-11-17
Original subject: `ab_ecommerce_storefront/IMP: let shoppers choose gift quantities`

User-facing changes:

- Introduced the gift quantity picker that this change refines.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/controllers/second_item_offer.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/static/src/js/product_card.js`
- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/tests/test_storefront_offers.py`
- `ab_ecommerce_storefront/views/homepage.xml`
- `ab_ecommerce_storefront/views/product.xml`
