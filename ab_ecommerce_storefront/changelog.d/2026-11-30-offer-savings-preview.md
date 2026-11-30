# Offer choice savings and totals

## Current changes before commit:

- Show the money saved with each two-item group choice directly below its price, including the same-product choice. Keep the percentage or fixed-price rule visible once above the choices.
- Show the selected offer-products total and savings above the cart action. Keep amounts visible without a scratch interaction or alternating percentage/money messages.
- Keep the gift/sparkle selection animation and short opacity feedback on totals, respecting reduced motion. Preserve the selected outline/checkmark and ordinary gift behavior; see [the scroll and motion follow-up](2026-11-30-offer-picker-scroll-motion.md).
- Calculate previews with unsaved Odoo sale orders/lines and the existing pricing, tax, pricelist, cheapest-item and single-offer selection methods. Do not create carts, orders, lines or coupons for previewing.
- Include existing eligible cart quantities/prices and fiscal positions. Return unavailable when the requested offer cannot apply, including when another offer has priority. Continue final cart validation through the existing add flow.
- Validate offer, selected IDs, quantities, product visibility, website, company and current cart before the scoped elevated preview. Return only formatted totals/savings and availability, without elevated records or client-supplied prices.
- Make the item-list and new preview routes read-only. Ignore stale asynchronous results and keep confirmation disabled until the current selection has a valid preview.
- Make existing cheapest-item tie ordering and current-order exclusions accept unsaved records while retaining persisted-record ordering.
- Add fourteen English source terms and translations in both Arabic catalogs, including EGP amounts displayed as pounds in Arabic. Clarify that selected quantities complete the offer, rather than claiming the cart already qualifies.

Files changed:

- `ab_ecommerce_storefront/controllers/second_item_offer.py`
- `ab_ecommerce_storefront/models/sheet_promotion.py`
- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-offer-savings-preview.md`

Validation:

- Fresh isolated install and targeted upgrades on `scratch_offer_savings_20261130`, HTTP/gevent 5969/5972, workers/cron disabled and a temporary data directory. The final database filter is restricted to that exact scratch database.
- Final run: 27 tests, zero failures/errors, including a real headless Chromium flow. Log: `/tmp/ab_offer_savings_qa/final-tests.log`; runner output: `/tmp/ab_offer_savings_qa/final-runner.txt`.
- Covers percentage/fixed-price savings, reverse primary/secondary order, repeated units, cheaper existing cart items, higher-priority offers, mixed-collection offers, percentage taxes, quantity-based pricelists, foreign products and foreign-site carts. Preview totals match actual cart totals, and preview requests preserve persisted order/line/coupon counts and original cart quantities.
- Browser checks cover per-card savings, matching selected-card/footer amounts, pending/ready states, selection switching, search persistence, quantity controls, no scratch reveal, selected states, reduced-motion selection, Arabic text/currency, RTL and footer/viewport bounds at 375x812, 812x375 and 1280x900.
- Exported the final POT through Odoo 19 before adding terms. Both Arabic catalogs pass `msgfmt --check-format`; the browser verifies translated savings labels and pound amounts.
- JavaScript syntax, Python parsing, full SCSS compilation, duplicate dictionary-key checks and diff whitespace checks pass. The trace helper lists only the two existing standalone operational scripts as unimported.
- The first browser attempt inherited the source config's live-database filter and timed out before any cart action. It generated one frontend CSS attachment in the temporary filestore. Its file was copied to the configured live filestore after verifying the exact asset URL, MIME type and SHA-1 checksum. The final successful test log contains only scratch-database activity.
- No pricing/inventory business data, running-store module upgrade, service restart, production package or Git commit was performed for this change. The new controller/JavaScript/code translations require the normal server reload and frontend asset rebuild for activation.

Commit: `f26237085e3932635a7ae889ac512768312060dd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: add collection discounts and linked carousel routing`

User-facing changes:

- Extended the group-offer picker whose choices now show contextual monetary savings.

Files changed:

- `ab_ecommerce_storefront/static/src/js/second_item_offer.js`
