# Group offers: cheapest-item rule and discount type

## Current changes before commit:

- Group offers require two eligible items. Apply the percentage discount or fixed final unit price to the cheapest eligible item only, once per order. Each website order may use one offer; a new order may qualify again.
- Add Percentage / Fixed Price radio choices to the group-offer form and imported-draft review form. Keep both value fields visible and make the inactive field readonly.
- Clear the fixed unit price when switching to percentage, including direct ORM writes with a stale fixed price. Retain an inactive percentage without applying it to fixed-price calculations. Infer existing fixed-price records correctly through computed stored mode fields.
- Default new group offers and review drafts to two qualifying items. Parse standalone percentage and fixed-price spreadsheet values as two-item groups with one cheapest benefit. Apply that rule to reviewed reference rows too, preserving their stable references and source evidence.
- Route source rows with other group sizes or benefit quantities to review rather than silently publishing different conditions.
- Correct the specifically authorized Dear Rollon promo-pack offer from one item at EGP 190 to two items with 30% off the cheapest item. Keep the imported source reference and generated program/rule/reward identities; update the English and Arabic display names and retain native tracked old/new values, actor and timestamp.
- Preserve the original November reference JSON and existing uncommitted offer, import, pricing-policy and UI work.

Files changed:

- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/models/offer_draft.py`
- `ab_ecommerce_storefront/wizard/offer_workbook.py`
- `ab_ecommerce_storefront/wizard/offer_sheet.py`
- `ab_ecommerce_storefront/views/storefront_offer_views.xml`
- `ab_ecommerce_storefront/views/offer_sheet_views.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/tests/test_offer_sheet_import.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-group-discount-mode.md`

Validation:

- Isolated database `scratch_dear_offer_20261130`, HTTP/gevent 5869/5872, workers/cron disabled, temporary data directory. Fresh install and targeted upgrades completed. The initial install exposed an existing `ab_website` prerequisite for active `ar_001`; activating that language in the scratch database resolved it without editing that module.
- Final targeted run: 50 tests, zero failures/errors. Covers import normalization, explicit second-item percentages, fixed-price groups, review for incompatible quantities, preservation of corrected terms during reimport, one-offer/one-application policy, foreign-product rejection, other-website/salesperson restrictions, cheapest-unit calculation and recalculation.
- New real-view Form tests exercise both discount selectors, readonly fields in both directions, direct ORM rejection of an invalid active value, and stale fixed-price removal. Switching from percentage to fixed price and back produces the expected cart totals.
- Percentage conversion tests cover one item without a discount, mixed products, repeated copies, and a larger cart receiving one cheapest-item discount only. Existing program, rule and reward identities remain unchanged.
- Odoo POT export supplied all five new terms. Both Arabic catalogs pass `msgfmt --check-format`; runtime `en_US` / `ar_001` checks confirm translated field labels, choices, form architecture and the group-policy message.
- Python/XML parsing, duplicate dictionary-key checks and diff whitespace checks pass. The trace helper reports only the two existing standalone operational scripts as unimported.
- Existing warnings concern optional custom config keys, unrelated controller deprecations, duplicate labels, existing icon/XPath checks and an invalid-upload test without a translation context.
- Scoped live correction used normal Odoo ORM as Administrator on `ecom19`, matching the website, company, stable sheet key and exact eligible product codes. Native tracking records the changed name, group size, rate and fixed price. No other live offer was rewritten.
- Live Arabic product HTML now states two items and 30% off one cheapest item. The live picker, queried with an empty guest cart and purchase quantity one, requires one additional selection and returns the four eligible products.
- Before/after configuration snapshots, live HTTP evidence, translation results and test logs are under `/tmp/ab_dear_offer_correction/`.
- The new selector/schema and importer code were installed/upgraded only on the scratch database. The running store still requires the normal targeted module update and process reload to expose the new selector and import implementation. No running-store module upgrade, server restart, production package or Git commit was performed.

Commit: `ede87d325e181c1cd3575aec59655c18d9980b44`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/IMP: manage and publish stock-checked offers`

User-facing changes:

- Added the stock-checked group-offer settings extended by the explicit discount selector.

Files changed:

- `ab_ecommerce_storefront/views/storefront_offer_views.xml`
