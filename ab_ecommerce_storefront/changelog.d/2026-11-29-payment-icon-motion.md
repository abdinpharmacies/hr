# Payment status icon feedback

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

- Reuse header lift, swing and scan keyframes for payment status, copy, action and support icons.
- Animate icons once on pointer hover and keyboard focus or activation.
- Keep checkout progress and next-step cards outside the animation selectors.
- Respect reduced-motion preferences and restrict hover effects to fine pointers.

Files changed:

- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-payment-icon-motion.md`

Validation:

- Compiled the complete storefront SCSS and checked whitespace.
- Verified the live Arabic payment page returns HTTP 200 and its debug RTL asset contains the new scoped selectors and animation rules.
- No UI strings, translations, checkout logic, database records or header rules changed for this update.
- Interactive hover and browser-history reproduction were not available through the connected browser tools.
