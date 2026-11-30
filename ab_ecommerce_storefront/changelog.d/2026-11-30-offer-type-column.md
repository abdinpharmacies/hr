# Offer type in the offers list

## Current changes before commit:

- Show Offer Type immediately after Name in the combined offers list.
- Reuse the storefront offer form's selection and translations for all seven types.
- Show imported loyalty offers as Product Group Promotion. Leave review drafts blank because they do not have an assigned offer type.
- Add the overview field reference to the existing Offer Type entry in the POT and both Arabic catalogs, preserving existing translations.

Files changed:

- `ab_ecommerce_storefront/models/offer_overview.py`
- `ab_ecommerce_storefront/views/offer_sheet_views.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-30-offer-type-column.md`

Validation:

- Installed on isolated `scratch_offer_type_20261130`, ports 5796/5797, workers and cron disabled. Activated `ar_001` before installation because the existing website setup expects it.
- Two existing overview permission/company-isolation tests passed: zero failures and errors.
- Rollback-only runtime checks passed for all seven storefront types, imported offers, unassigned drafts, the rendered list architecture, and the Arabic heading and all seven labels under `ar_001`.
- Exported the module POT through Odoo 19 to `/tmp/ab_offer_type_export.pot` and verified the new field reference. Both Arabic catalogs pass `msgfmt --check-format`; Python/XML parsing and `git diff --check` pass.
- Existing warnings concern duplicate Company/Origin labels and class-based XPath in unrelated views; no new field or list-view warning was reported. The two unimported tools are existing standalone operational scripts.
- Evidence: `/tmp/ab_offer_type_install_final.log`, `/tmp/ab_offer_type_runtime.py`, `/tmp/ab_offer_type_runtime.log`. No named development/production database upgrade or service restart was performed.

## Recent relevant commit

- Commit: `600e810b240a1bc524ea218d357a88b67bcf6e2f`
- Author: Mohamed Fawzy
- Date: 2026-11-24
- Original subject: `ab_ecommerce_storefront/FIX: translate the description source on discount choices`
- Translate the Description source label in offer discount choices.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
