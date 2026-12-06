# Images on the Abdin product form

## Recent relevant commit

Commit: `91cc1961c339ab8ae40ce6b59869082f40fef07d`
Author: Mohamed Fawzy
Date: 2026-12-03
Original commit subject: `ab_ecommerce_storefront/IMP: manage stopped image tasks from the batch dialog`

- Manage stopped image tasks from the image batch dialog.

Files changed:

- `changelog.d/2026-12-03-image-task-cancellation.md`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/image_sync_batch.py`
- `tests/test_image_sync_batch.py`
- `tests/test_image_sync_batch_ui.py`
- `views/image_sync_batch_views.xml`

## Current changes before commit:

- Add Odoo's editable product image widget beside the Abdin product title, appearing at the upper left in Arabic.
- Show and edit the linked eCommerce product image through normal ORM access checks, including archived products.
- Retain uploads for products without an eCommerce link and transfer them during an explicit product synchronization that creates or links a product.
- Clear transferred pending images so later image edits on the native product form are preserved.
- Keep image uploads independent of publication and preserve existing product and company permissions.
- Enforce native product write access before saving pending uploads, including direct ORM/RPC creation and writes; check linked product record rules before accepting a pending replacement.
- Translate both image field labels in both Arabic catalogs.
- Add focused development tests for uploads, synchronization, image replacement/removal, form translations and denied access.

Files changed:

- `models/__init__.py`
- `models/ab_product.py`
- `views/ab_product_views.xml`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `tests/__init__.py`
- `tests/test_ab_product_image.py`
- `changelog.d/2026-12-06-abdin-product-image.md`

## Validation

- Odoo 19 isolated fresh installation completed on `scratch_ab_product_image_20261206` after activating Arabic. The initial attempt exposed the existing `ab_website` prerequisite that `ar_001` must already be active; no dependency code was changed.
- Targeted storefront upgrade and `TestAbProductImage` plus `TestStorefrontImageFilter`: **14 tests, 0 failures, 0 errors**, using ports 5069/5072, workers and cron disabled. Log: `/tmp/ab-product-image-validation/tests-verified.log`.
- Initial test runs exposed incorrect test-group assumptions; the final fixtures use both internal-user and native product-manager groups. Security coverage includes pending-upload creation/writes, source rules, native template ACLs/rules and other-company reads/writes.
- Runtime form architecture and English/Arabic field labels passed. No browser screenshot or interactive upload tour was run.
- Python syntax, XML parsing, `git diff --check` and `msgfmt --check-format` for both Arabic catalogs passed. No module-specific linter configuration exists.
- All added runtime files are imported or already covered by the manifest. The trace helper's two unlisted tool scripts are existing standalone administration utilities.
- Existing duplicate-label warnings concern contact-company and offer-discount fields; none concern the added image fields.
- No live database upgrade, deployment or running Odoo restart was performed. Development tests remain outside any production packaging step.
