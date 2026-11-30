# Storefront offer deletion

## Current changes before commit:

- Enable deletion from the Storefront Offers list for Sales Managers, Settings administrators and authorized website designers. Resolve overview rows to their owning records and enforce both sets of ACLs and company rules.
- Delete the custom offer record and its generated price rules. Retain inactive internal reward programs needed by historical order lines, hide them from offer overview/import previews and prevent accidental reactivation.
- Preserve confirmed order lines, prices, discounts, quantities and totals. Retain the usage audit with an offer name snapshot and company isolation derived from the original order.
- Remove deleted-offer rewards and recompute affected price lines only in open quotations and carts. Lock affected orders before deciding whether they are still open.
- Allow a deleted spreadsheet offer to be imported again using the existing internal program and stable source reference.
- Keep English source strings and add the new labels and validation message to both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-offer-deletion.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/offer_draft.py`
- `ab_ecommerce_storefront/models/offer_overview.py`
- `ab_ecommerce_storefront/models/sheet_promotion.py`
- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/tests/test_offer_sheet_import.py`
- `ab_ecommerce_storefront/tests/test_sheet_promotion.py`
- `ab_ecommerce_storefront/tests/test_storefront_offers.py`
- `ab_ecommerce_storefront/views/offer_sheet_views.xml`
- `ab_ecommerce_storefront/wizard/offer_sheet.py`

Validation:

- Fresh installation completed on isolated `scratch_offer_delete_20261129`, with Arabic loaded before the custom module. After correcting incomplete fixtures and explicit English assertion contexts, 95 storefront/import tests passed with zero failures/errors; another 17 sheet-promotion tests passed, including deleting a confirmed group offer and reimporting it with different terms while preserving the original order.
- Logs: `/tmp/ab_offer_delete_qa/final_tests.log` and `/tmp/ab_offer_delete_qa/group_final.log`. The duplicate-key SQL log is expected in the existing uniqueness test. Existing warnings cover duplicate contact labels, unrelated view class selectors and the workbook parser's invalid-input translation context.
- Both Arabic catalogs pass `msgfmt --check-format`; changed Python/XML parse and `git diff --check` pass. Runtime `en_US`/`ar_001` field labels and New Storefront Offer action names differ as expected. Administrator deletion access and the overview list's enabled delete control pass runtime checks.
- A separate full-clone restore filled the disk and stopped PostgreSQL. Both incomplete backup files and the partial clone were removed; the user started PostgreSQL again. The completed parallel archive is retained privately at `/tmp/ab_offer_delete_qa/ecom19_before_offer_delete_dump` and passes a full archive read, but a complete restore was not verified. No further full clone was attempted.
- Targeted local upgrade of `ab_ecommerce_storefront` on `ecom19` completed without errors, followed by Odoo's supported graceful reload. Six original trial offers were deleted through the overview model as the configured administrator. All six usage audits remain, and a transactional comparison confirms unchanged financial values across 30 existing sale/cancelled orders and 66 lines. No custom offers remain on that website.
- Local evidence: `/tmp/ab_offer_delete_qa/local_upgrade.log`, `/tmp/ab_offer_delete_qa/local_delete.log`, `/tmp/ab_offer_delete_qa/confirmed_financials_before.json` and `/tmp/ab_offer_delete_qa/local_delete_result.json`. No business orders, products, pricelists or inventory records were deleted.
