# Applied offer history

## Current changes before commit:

- Add an Applied Offers button to Storefront Offers for Sales Managers and Settings administrators. Open a read-only list/form showing the saved offer name, offer status, sales order, customer, application date and order status.
- Include deleted offers with their original name snapshot and a Deleted status. Add filters for deleted/active offers and grouping by offer, customer and application month.
- Record every newly confirmed order that benefits from a custom storefront offer, including repeated use by the same customer on another order. Retain the existing constraint identity while extending its key to include the order, so duplicate records for the same order remain rejected.
- Capture the offer name when usage is recorded and retain that name if the offer is renamed before deletion. Preserve existing historical rows without backfilling or rewriting their data.
- Grant Sales Managers read access only. Keep create/write/delete denied to normal administrators and managers, deny lower roles, and retain company isolation derived from the original order.
- Maintain English source and both Arabic catalogs, including selection references for the new offer status.

Files changed:

- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-applied-offers.md`
- `ab_ecommerce_storefront/models/storefront_offer.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/views/offer_sheet_views.xml`
- `ab_ecommerce_storefront/tests/test_storefront_offers.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`

Validation:

- Fresh installation on small isolated `scratch_offer_history_20261129`, ports 5669/5672, workers and cron disabled. No local database clone was created.
- 72 storefront tests passed with zero failures/errors, including deleted name snapshots, repeated customer use, read-only history, denied roles and cross-company direct reads. Another 43 import/group tests passed with zero failures/errors.
- Logs: `/tmp/ab_offer_history_qa/install_tests.log` and `/tmp/ab_offer_history_qa/import_group_tests.log`. The uniqueness test intentionally logs a duplicate-key SQL error inside a rolled-back savepoint.
- Both Arabic catalogs pass `msgfmt --check-format`. Python/XML parse and `git diff --check` pass. The trace helper reports only the two existing standalone operational scripts as unimported.
- Runtime checks confirm the button, read-only views/ACLs, per-order constraint definition and English/Arabic action/status labels on both the isolated database and local `ecom19`.
- Targeted `ab_ecommerce_storefront` upgrade on local `ecom19` and supported graceful Odoo reload completed. The page exposes six retained deleted-offer history records. Financial comparison confirms the previous 30 orders and 66 lines are unchanged; the local web login responds HTTP 200.
- Evidence: `/tmp/ab_offer_history_qa/local_upgrade.log`, `/tmp/ab_offer_history_qa/local_runtime.log` and `/tmp/ab_offer_history_qa/local_runtime_result.json`.
