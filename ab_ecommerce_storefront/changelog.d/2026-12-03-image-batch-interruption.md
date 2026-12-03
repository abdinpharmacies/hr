# Image batch interruption feedback

## Current changes before commit:

- Detect a stopped image-processing worker after an Odoo restart and show the saved counts and remaining work in the batch screen.
- Keep polling after a temporary connection loss, and replace the active progress bar with a clear interruption message when the worker has stopped.
- Cancel only the stopped job for the same batch and company before resuming its pending files; retain completed files and review results.
- Translate the new feedback in both Arabic catalogs and verify the English and Arabic browser flows.
- Reopen the latest saved image batch for the current uploader and company when starting image synchronization again; keep the separate new-batch action.
- Save a pause request without locking the processing batch; the worker applies it at the next chunk boundary and keeps completed images.
- Show before and uploaded image thumbnails in batch and review lists, saving the original image at scan time so successful rows keep an accurate comparison.
- Verify updated and unchanged file statuses against saved image snapshots, and check the new columns in English and Arabic browser flows.
- Open the existing published website product page in a new tab from successful image rows so staff can verify the live image without changing product data.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-03-image-batch-interruption.md`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/models/image_sync_wizard.py`
- `ab_ecommerce_storefront/static/src/js/image_batch_progress.js`
- `ab_ecommerce_storefront/static/src/scss/image_sync_wizard.scss`
- `ab_ecommerce_storefront/static/src/xml/image_sync_upload.xml`
- `ab_ecommerce_storefront/tests/test_image_sync_batch.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch_ui.py`
- `ab_ecommerce_storefront/views/image_sync_batch_views.xml`

Validation:

- A targeted upgrade on `scratch_image_interruption_20261203` passed four focused Odoo tests across three runs: stopped-worker resume, Arabic interruption UI, Arabic notification translations, and denied direct actions. All final runs reported zero failures and errors.
- A targeted upgrade on `scratch_image_batch_preview_20261203` passed the reopen test, including latest-batch selection and company separation, with zero failures or errors.
- A targeted upgrade passed the pause request, paused-generation safety, and reopening tests, with zero failures or errors.
- A targeted upgrade on the preview database passed five tests for before/after display, Arabic and English browser rendering, applied/unchanged statuses, and access denial, with zero failures or errors.
- A targeted upgrade passed three focused tests for the product-page link, applied status, and denied access, with zero failures or errors.
- The product-page action and Arabic view translation tests passed with zero failures or errors.
- A real two-transaction pause check on the preview database saved the request during a concurrent batch update in 0.391 seconds and paused the batch at the next worker step.
- A targeted upgrade passed five pause, safety, and English/Arabic browser tests with zero failures or errors.
- The last targeted upgrade passed the pause request, Arabic view translation, and browser pause-flow tests with zero failures or errors.
- Both Arabic catalogs passed `msgfmt --check-format`; changed Python, XML, and JavaScript parsed; `git diff --check` passed.
- The earlier scratch database and filestore were removed. The preview database remains available; the user's Odoo service was not upgraded or restarted.

## Recent relevant commit

Commit: `fd4d15ad6ce1ee851ac16a421c20c5256b3a4bd6`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/IMP: process image uploads in persistent audited batches`

User-facing changes:

- Save uploaded image files, processing checkpoints, review decisions, and activity history in persistent batches.
- Provide pause and resume actions for unfinished image processing.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-image-batches.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-image-dialog.md`
- `ab_ecommerce_storefront/controllers/image_sync_upload.py`
- `ab_ecommerce_storefront/data/image_sync_queue.xml`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/models/image_sync_wizard.py`
- `ab_ecommerce_storefront/security/image_sync_rules.xml`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/static/src/js/image_batch_progress.js`
- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
- `ab_ecommerce_storefront/static/src/scss/image_sync_wizard.scss`
- `ab_ecommerce_storefront/static/src/xml/image_sync_upload.xml`
- `ab_ecommerce_storefront/tests/__init__.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch_ui.py`
- `ab_ecommerce_storefront/tests/test_image_sync_upload.py`
- `ab_ecommerce_storefront/views/image_sync_batch_views.xml`
- `ab_ecommerce_storefront/views/image_sync_wizard_views.xml`
