# Image upload cancellation

## Current changes before commit:

- Abort the active browser upload request when its wizard is destroyed and stop subsequent upload steps from using the closed wizard.
- Keep upload validation errors in the open wizard without a second record reload that can raise an unhandled error after cancellation.
- Open the returned image batch without first reloading the outgoing wizard, and ignore duplicate file selections while an upload is active.
- Display the existing translated upload failure message for unexpected technical errors inside the wizard, while preserving specific upload validation and connection messages.
- Preserve existing English source messages and Arabic translations; no user-facing strings changed.

Files changed:

- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
- `ab_ecommerce_storefront/changelog.d/2026-12-23-image-upload-lifecycle.md`

Validation:

- Fourteen Node tests passed using the actual widget source with mocked Owl lifecycle, record, action, and XMLHttpRequest interfaces. These include reproducing the escaping `Component is destroyed` error in the original source, cancellation at each upload stage, folder/ZIP success, a ZIP without supported images, retry, cancellation followed by reopening, and simple messages for unexpected record/navigation errors.
- JavaScript syntax, both Arabic catalogs with `msgfmt --check-format`, and `git diff --check` passed.
- No live browser/Odoo integration test or module upgrade was run. PostgreSQL was unavailable through the local sandbox socket. The running service and database were not changed.
- Reproducible development test: `outputs/validation/image-upload-lifecycle-20261223/test_upload.mjs`.

## Recent relevant commit

Commit: `fd4d15ad6ce1ee851ac16a421c20c5256b3a4bd6`
Author: Mohamed Fawzy
Date: 2026-11-30
Original subject: `ab_ecommerce_storefront/IMP: process image uploads in persistent audited batches`

User-facing changes:

- Open the persistent image batch after uploading files for review before application.

Files changed (upload widget scope):

- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
