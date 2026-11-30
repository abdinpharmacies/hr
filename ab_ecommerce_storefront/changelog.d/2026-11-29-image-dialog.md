# Image synchronization dialog

## Current changes before commit:

- Keep uploaded image batches, review forms, scanning, application, pause/resume and batch history in the synchronization dialog without navigating away from the underlying page.
- Open history rows using native Odoo list actions. Return from image review to its batch, or start another upload from the batch/history dialog.
- Preserve administrator/company checks and the existing persistent background processing.
- Maintain English and both Arabic catalogs for the return action and reused dialog labels.

Files changed:

- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/models/image_sync_wizard.py`
- `ab_ecommerce_storefront/controllers/image_sync_upload.py`
- `ab_ecommerce_storefront/views/image_sync_batch_views.xml`
- `ab_ecommerce_storefront/tests/test_image_sync_upload.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch_ui.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-image-dialog.md`

## Validation

- Loaded the changed views through a targeted module upgrade in isolated `scratch_image_dialog_20261129`, ports 5469/5472. The fresh database required Arabic activation for the existing website setup dependency.
- Final ORM/upload/access/company suite: 32 tests passed, zero failures/errors (`/tmp/ab_image_dialog_qa/orm_final.log`). E-Plus boundaries were mocked.
- Five distinct browser scenarios passed across focused runs: English and Arabic dialog navigation (including the translated return button), upload/scan/pause/resume in one dialog, saved grid choices, and Arabic history/RTL. The dialog checks assert a stable page URL and exactly one dialog throughout. Final navigation logs: `english_final.log` and `arabic_final.log`; existing grid/history successes: `verified.log`; upload workflow success: `browser.log` under the same QA directory. Earlier diagnostic runs were not clean full-suite passes; two later aggregate runs were interrupted, so no single 37-test pass is claimed.
- Runtime form rendering returned `Back to Image Batch` for `en_US` and `الرجوع إلى دفعة الصور` for `ar_001`. Both PO format checks, Python/XML parsing and diff whitespace checks passed.
- Expected warnings cover mocked E-Plus failures, duplicate ZIP validation and existing dependency configuration/manifest/deprecation warnings. Two existing standalone tools remain intentionally outside addon imports.
- No deployment, live database upgrade or service restart was performed. The task-created scratch database and filestore were removed after validation; the credential-bearing temporary configuration was removed. QA logs remain under `/tmp/ab_image_dialog_qa/`.

## Relevant earlier commit

Commit: `fa0353ef9cffa3d4932e24407c67fe203faafbcf`
Author: Mohamed Fawzy
Date: 2026-11-09
Original subject: `ab_ecommerce_storefront/IMP: upload product images from device`

User-facing changes:

- Upload product image folders or ZIP files from the user's device before reviewing matches.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/controllers/__init__.py`
- `ab_ecommerce_storefront/controllers/image_sync_upload.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/image_sync_wizard.py`
- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
- `ab_ecommerce_storefront/static/src/scss/image_sync_wizard.scss`
- `ab_ecommerce_storefront/static/src/xml/image_sync_upload.xml`
- `ab_ecommerce_storefront/tests/__init__.py`
- `ab_ecommerce_storefront/tests/test_image_sync_upload.py`
- `ab_ecommerce_storefront/views/image_sync_wizard_views.xml`
