# Review and update storefront barcodes

## Recent relevant commit

Commit: `60a0fe07982a18566a2da86768fdffb604999421`
Author: Mohamed Fawzy
Date: 2026-12-06
Original commit subject: `ab_ecommerce_storefront/IMP: edit images from Abdin product forms`

- Add product image editing to the Abdin product form while enforcing native product permissions.

Files changed:

- `changelog.d/2026-12-06-abdin-product-image.md`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/ab_product.py`
- `tests/__init__.py`
- `tests/test_ab_product_image.py`
- `views/ab_product_views.xml`

## Current changes before commit:

- Add a separate Update Barcodes action to Abdin product lists, kanban headers and forms, and the native product Eplus Stock tab.
- Default to the existing local `ab_product.barcode_ids` data maintained by replication; the action does not initiate a remote replication download or change master barcode relationships.
- Offer an explicit E-Plus source that reads `Item_Catalog.itm_int_code`, matching the product code and E-Plus ID. Use the existing connector behind a private method, without exposing its public credential methods on the update model.
- Stage a read-only preview before applying, reject ambiguous source products, multiple source barcodes, duplicate source ownership, and conflicts with other products or unit barcodes, including archived records.
- Require explicit confirmation before clearing an existing barcode when the matched source product has no barcode. Missing or inaccessible source products never authorize clearing.
- Revalidate source values, current barcodes, identities and target access at application time. Lock the request and target records and apply all changes in one savepoint, supporting swaps and existing duplicate corrections without partial updates.
- Preserve E-Plus-approved website barcodes during subsequent website synchronization while the source product identity still matches. Selecting the replication source again releases this approval.
- Preserve native product write permissions in addition to requiring Inventory Manager or Settings access. Apply company rules to headers and lines and reject foreign-company targets and forged RPC/default values.
- Retain immutable old/new barcode values, source, applying user and timestamp, with a history action on native product forms.
- Translate the action, preview, audit fields and errors in both Arabic catalogs. Keep development regression tests outside runtime packaging.

Files changed:

- `__manifest__.py`
- `models/__init__.py`
- `models/barcode_update.py`
- `security/ir.model.access.csv`
- `security/barcode_update_rules.xml`
- `views/barcode_update_views.xml`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `tests/__init__.py`
- `tests/test_barcode_update.py`
- `changelog.d/2026-12-06-barcode-update.md`

## Validation

- Used disposable database `scratch_ab_storefront_barcode_20261206`, the ecommerce addons root, Python `/opt/odoo19/venv19/bin/python`, disabled workers/cron, and alternate test ports. The working `ecom19` database was not upgraded and its Odoo service was not restarted.
- A pristine install exposed an existing failure at `data/storefront_loyalty_offers.xml:38`: three empty legacy loyalty records are missing. Installation proceeded after creating bounded legacy prerequisites only in the scratch database; no loyalty source files were changed for this task. A pristine installation without these prerequisites remains blocked by that existing defect.
- A targeted upgrade completed with **25 tests, 0 failures, 0 errors** in `/tmp/ab_barcode_validation/security-verified.log`. After adding company checks to audit relations and a native ACL regression, the final focused Odoo loader run passed **26 tests**, including actual full website synchronization after an E-Plus correction. Evidence: `/tmp/ab_barcode_validation/focused-tests.log`; runner: `/tmp/ab_barcode_validation/run_focused_tests.py`.
- Several broader/server test runs received external interrupts and are not claimed as passed. The final focused run completed successfully. Port 5169 was occupied by another validation process and was left untouched; completed server checks used free alternate ports 5269/5272.
- Runtime `get_view` checks under `en_US` and `ar_001` confirmed different translated native buttons, preview/apply labels, dialog title and source choices. Both PO catalogs passed `msgfmt --check-format`; changed terms have translations in both catalogs.
- Removed the scratch database and its filestore after verification; logs and reproducible validation scripts remain under `/tmp/ab_barcode_validation`.
- Python AST parsing, XML parsing and whitespace checks passed. All new runtime files are imported/listed. The trace helper reports only the two existing standalone administration scripts as unlisted.
- E-Plus SQL uses parameterized product/barcode filters and normal reads without `NOLOCK`; only global catalog identifiers are read, with no stock, sales, branch or external writes. The barcode column is documented in the [E-Plus schema reference](https://github.com/Hossam-elsheikh/e-plus-structure/blob/main/e-plus-db.md). Live source validation was unavailable: the local E-Plus connection failed its connectivity check, and the remote Odoo connector had an invalid encrypted-password setting. External reads were mocked in regression tests; no production barcode correction is claimed.
- Existing warnings about other modules, duplicate contact/offer labels and pre-existing views are unrelated to this change. No new hooks, migrations, cron jobs, demo files, JavaScript assets or PostgreSQL business-data SQL were added.
