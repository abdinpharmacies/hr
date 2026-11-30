# Group offer wording

## Current changes before commit:

- Use a natural two-item description for percentage and fixed-final-price group offers, with the one-offer-per-order restriction and eligible-group scope stated once.
- Match the requested Arabic percentage wording, including the dual form for two items and the phrase for the lowest-priced item.
- Use the complete group-offer description directly on product pages and in the picker, without appending the old repeated notice.
- Preserve discount calculations, eligibility, offer priorities and the one-application-per-order enforcement.
- Add English source terms and matching entries in both Arabic catalogs without replacing existing entries.

Files changed:

- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/models/website.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-group-offer-wording.md`

Validation:

- Exported the module POT through Odoo 19 before adding the two terms; preserved all unrelated translations and existing working changes.
- Verified both percentage and fixed-price descriptions under `en_US` and `ar_001` using unsaved records and a rolled-back Odoo shell transaction. Arabic percentage output matches the requested sentence exactly, contains the one-offer notice once, and omits the removed phrase.
- Both Arabic catalogs pass `msgfmt --check-format`. Python parsing and diff whitespace checks pass.
- No stored business records, pricing rules, database schema or running processes changed. The running process needs its normal code/translation reload to serve the updated wording.
- Evidence: `/tmp/ab_offer_wording_qa/storefront.pot` and `/tmp/ab_offer_wording_qa/runtime.json`.

Commit: `4d27b9edd16480a6a2a369904b55c566287923bd`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_storefront/FIX: sort draft reasons and link loyalty offer banners`

User-facing changes:

- Extended the website offer presentation whose description assembly is adjusted here.

Files changed:

- `ab_ecommerce_storefront/models/website.py`
