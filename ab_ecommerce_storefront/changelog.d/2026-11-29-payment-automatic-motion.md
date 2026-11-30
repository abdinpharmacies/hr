# Automatic payment illustration motion

## Recent relevant commit

Commit: `f26237085e3932635a7ae889ac512768312060dd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: add collection discounts and linked carousel routing`

User-facing changes:

- Refine storefront collection discounts and carousel presentation.

Files changed relevant to this update:

- `ab_ecommerce_storefront/static/src/scss/storefront.scss`

## Current changes before commit:

- Play the payment-method illustration automatically three times when its page interaction starts. Allow 900 ms per run and a one-second rest between runs; the final run ends at 4.7 seconds.
- Replay the artwork on pointer hover, activation or focus, including restarting an animation already in progress.
- Stop movement and cancel pending repeats when reduced motion is enabled. Clear timers and the preference listener when the interaction is destroyed.
- Keep the existing artwork, other payment icon feedback and bilingual text.

Files changed:

- `ab_ecommerce_storefront/static/src/js/payment_status.js`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-payment-automatic-motion.md`

Validation:

- Six deterministic JavaScript checks pass for automatic timing/count, hover replay/restart, touch activation, reduced motion, preference changes and lifecycle cleanup. These checks use controlled timers and DOM/Interaction stubs.
- Odoo 19 JavaScript transpilation, JavaScript syntax, complete storefront SCSS compilation and whitespace checks pass.
- No user-facing strings were added or changed. Both Arabic catalogs pass `msgfmt --check-format`.
- The existing asset declarations already include both changed source files. No database upgrade is needed for this asset-only change; no service was restarted.
- Real browser playback and the served asset bundle were not verified in this session.
