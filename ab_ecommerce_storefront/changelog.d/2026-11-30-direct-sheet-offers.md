# Spreadsheet offers without loyalty programs

## Recent relevant commit

Commit: `50a25a553ad196cc5bf2b6cf71377a1e1596eca2`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/FIX: preserve loyalty history when removing legacy imported offers`

- Preserve confirmed loyalty history when removing legacy imported offers from the combined list.

Files changed:

- `models/offer_overview.py`
- `tests/test_storefront_offers.py`
- `changelog.d/2026-11-30-legacy-offer-deletion.md`

## Current changes before commit:

- Import, review, publish and reimport spreadsheet group offers directly as storefront offers without creating or adopting loyalty programs.
- Calculate one group benefit per order using a module-owned service discount line, preserving exact currency amounts, commercial product prices and the existing tax-free website policy.
- Share calculation between product-page savings previews and cart application; preserve priorities, dates, website/company boundaries, sales allocations and confirmed usage history.
- Hide managed discount lines from cart quantity controls and reorder, omit them from copied orders, and protect financial fields against direct ORM edits.
- Restore draft-cart totals when an offer is deleted while retaining confirmed order amounts and identifying historical benefit lines through the stable service XML ID.
- Keep deleted legacy seed programs absent on upgrades, preserve their XML IDs, and make these legacy defaults inactive on fresh installations.
- Add the new service-product translation in both Arabic catalogs, preserving existing entries.

Files changed:

- `__manifest__.py`
- `controllers/second_item_offer.py`
- `data/direct_sheet_offer.xml`
- `data/storefront_loyalty_offers.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/direct_sheet_offer.py`
- `models/offer_draft.py`
- `models/offer_order_policy.py`
- `models/sale_order.py`
- `models/storefront_offer.py`
- `models/website.py`
- `tests/test_offer_sheet_import.py`
- `tests/test_sheet_promotion.py`
- `wizard/offer_sheet.py`
- `changelog.d/2026-11-30-direct-sheet-offers.md`

Validation:

- Odoo 19, isolated `scratch_direct_sheet_20261130`, ports 5069/5072, no workers or cron. Initial fresh installation required loading `ar_001` for the existing `ab_website` setup; a later attempt was interrupted. The subsequent installation completed and exposed issues corrected before the final passing tests.
- Final targeted test upgrade: 62 tests passed, zero failures/errors. Evidence: `/tmp/direct_sheet_tests_v4.log`. The 66-test statistics line includes fixture accounting; the result summary reports 62 executed tests.
- Targeted upgrade after removing an unused legacy seed program completed without registry/loading errors: `/tmp/direct_sheet_final_upgrade.log`.
- Runtime checks confirmed the deleted seed stayed absent and the import action and new service product differ between English and Arabic. The new product term needed a narrowly scoped overwrite import on the scratch database because it was initially created before its translation existed; no unrelated terms were overwritten.
- Python and XML parsing, both catalogs with `msgfmt --check-format`, and `git diff --check` pass. Two existing standalone tools are intentionally outside model imports.
- Existing warnings concern unrelated dependency manifest metadata, duplicate Company labels, inherited view class selectors, icon accessibility labels and a deprecated testimonial translation reference.
- Development tests remain in the repository and must be excluded from runtime packaging. No hooks, migrations or changes to external databases were introduced.

Authorized demo cleanup, separate from code deployment:

- Deleted 42 storefront offers, 222 review drafts and 85 unused legacy discount/loyalty programs through Odoo ORM on `ecom19`.
- Retained five inactive programs with historical transaction/card references. Gift cards and eWallet programs were outside offer cleanup.
- Confirmed order totals were unchanged; storefront offers and drafts were verified empty.
- PostgreSQL custom-format backup verified with `pg_restore -l`: `/opt/odoo19/backups/ecom19_before_offer_removal_20261130_114329.dump`. This backup does not include the filestore.
- Code changes are local and require a targeted module upgrade before the new import behavior is available on the demo.
