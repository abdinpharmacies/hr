# Product image batches and activity history

## Current changes before commit:

- Retain uploaded files in persistent image batches independently of the temporary upload wizard. Distinguish receiving files, scanning, reviewing and applying selected images.
- Show a batch activity log with timestamp, actor and saved counts for each stage and checkpoint. Retain file-level attempts so retries cannot overwrite the original result.
- Count only files in the upload. Review Copy filenames explicitly, choose one of competing images, compare current/proposed images, and download the review list.
- Retry selected problem files without repeating successful files. Run bounded background checkpoints, pause and resume pending work, and retain completed checkpoints across interruptions.
- Preserve the previous image and publication state on failure. Recheck the reviewed target and checksum under a product row lock; bind new website products to the batch company and website.
- Enforce administrator access, company isolation, protected processing state and immutable audit history through ORM/RPC as well as views.
- Keep English source strings and merge task-specific references/translations in both Arabic catalogs and the module POT.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/models/image_sync_wizard.py`
- `ab_ecommerce_storefront/controllers/image_sync_upload.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/security/image_sync_rules.xml`
- `ab_ecommerce_storefront/data/image_sync_queue.xml`
- `ab_ecommerce_storefront/views/image_sync_batch_views.xml`
- `ab_ecommerce_storefront/views/image_sync_wizard_views.xml`
- `ab_ecommerce_storefront/static/src/js/image_batch_progress.js`
- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
- `ab_ecommerce_storefront/static/src/xml/image_sync_upload.xml`
- `ab_ecommerce_storefront/static/src/scss/image_sync_wizard.scss`
- `ab_ecommerce_storefront/tests/__init__.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch.py`
- `ab_ecommerce_storefront/tests/test_image_sync_batch_ui.py`
- `ab_ecommerce_storefront/tests/test_image_sync_upload.py`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-11-29-image-batches.md`

Validation:

- Targeted upgrade on neutralized clone `scratch_image_batch_20261129`, ports 5269/5272: 27 ORM/upload tests passed; the additional queue test passed in the subsequent browser run.
- Fresh install on `scratch_image_batch_clean_20261129`, ports 5369/5372, with Arabic active: 28 ORM/upload/access tests passed, zero failures/errors. E-Plus boundaries were mocked.
- Final targeted upgrade and full suite on that clean installation: 33 tests passed, zero failures/errors, including two Chromium flows for English/Arabic history, RTL, saved grid choices and the Arabic browser translation payload. The timestamp test verifies distinct event times within one transaction. Final log: `/tmp/ab_image_batch_qa/verified.log`.
- Existing warnings cover duplicate contact Company labels, unrelated checkout/portal XPath class selectors and an old testimonial translation occurrence. Mocked outage tests intentionally log E-Plus unavailability; duplicate ZIP paths intentionally trigger a standard-library warning.
- Python/XML parsing, JavaScript syntax, both PO format checks and diff whitespace checks passed. New files are imported/loaded; two existing standalone tools remain intentionally outside addon imports.
- Validation logs are under `/tmp/ab_image_batch_qa/`. The source clone has existing missing filestore objects, which produced informational FileNotFoundError logs; the clean installation provides independent runtime evidence.
- No deployment, service restart, production data change or external database query was performed. Existing reports are not retroactively converted into new batches.
- Hard worker termination and a real E-Plus outage were not executed. Paused generations, bounded queued jobs, lock retries, transaction rollback and simulated connection failures were tested.
- Both task-created scratch databases and their filestores were removed after validation. The temporary source dump and credential-bearing test configuration were also removed; validation logs were retained privately.

## Relevant earlier commit

Commit: `fa0353ef9cffa3d4932e24407c67fe203faafbcf`
Author: Mohamed Fawzy
Date: 2026-11-09
Original subject: `ab_ecommerce_storefront/IMP: upload product images from device`

User-facing changes:

- Upload a folder or ZIP from the user's device before scanning product image matches.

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
