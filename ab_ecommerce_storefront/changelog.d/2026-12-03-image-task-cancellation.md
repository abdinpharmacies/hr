# Image task cancellation

## Current changes before commit:

- Allow administrators to cancel the failed or stopped background task from its image batch dialog using the existing queue cancellation workflow.
- Keep uploaded images, completed files and pending work; record the actor and allow resuming later in the same dialog.
- Check company, exact batch records, task method, current task state and worker liveness before cancellation.
- Include older image batches in history by removing the default Today filter.
- Add English/Arabic cancellation labels, confirmation, result and error messages.
- Cover successful cancellation, live/waiting task denial, unauthorized/cross-company calls, mismatched tasks, stale work and English/Arabic dialog behavior.
- Legacy website changes are documented separately in `2026-12-03-legacy-website-urls.md`; they are outside this change.

Files changed:
- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/views/image_sync_batch_views.xml`
- `ab_ecommerce_storefront/tests/test_image_sync_batch.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch_ui.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/2026-12-03-image-task-cancellation.md`

## Recent relevant commit

- Commit: `8c7fd45ed44b9c26bc33ae9b505bf19a50ee77ac`
- Author: Mohamed Fawzy
- Date: 2026-12-03T12:34:42+02:00
- Original subject: ab_ecommerce_storefront/IMP: improve image batch recovery and review
- Added interrupted batch feedback, preserved reviewed results and supported resuming stopped image processing.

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

Validation: 39 image-batch model tests and 2 Chrome dialog tests passed on a disposable database with an exact database filter, including English and Arabic cancellation, company/role checks, retained file states and remaining-work controls. Both Arabic catalogs passed msgfmt --check-format.
