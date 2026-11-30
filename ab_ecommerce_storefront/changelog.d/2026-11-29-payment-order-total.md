# Cash-on-delivery order total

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

- Label the cash-on-delivery payment summary amount as Order total.
- Add a delivery-fee exclusion note at the bottom of the same summary, using readable dark green text on a soft green background with an information icon.
- Maintain English source strings and the requested wording in both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/views/portal.xml`
- `ab_ecommerce_storefront/static/src/scss/storefront.scss`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-payment-order-total.md`

Validation:

- Parsed the XML and compiled the complete storefront SCSS; the note has a 6.97:1 text contrast ratio.
- Installed the storefront successfully on an isolated temporary database after activating the Arabic language required by its existing website dependency.
- Checked eight actual QWeb renders in `en_US` and `ar_001`, including confirmed/failed cash-on-delivery and successful/pending online payments. Verified the requested Arabic text, unchanged amount, note placement and cash-on-delivery condition.
- Exported the installed module POT and appended only the two new entries to the existing POT and both Arabic catalogs. Both catalogs pass `msgfmt --check-format`; whitespace checks pass.
- The installation reports an existing duplicate Company field label on `ab_contact_message`; no errors were reported by the successful installation run. The full business test suite was not run for this presentation-only change.
- No running-site module upgrade or server restart was performed. A targeted storefront upgrade is required to load the change on the running website.
