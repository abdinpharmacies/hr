# Empty pending-image bookkeeping

## Current changes before commit:

- Skip the pending-image reset when the synchronized products have no pending image.
- Prevent an empty-recordset write from triggering replica write protection and blocking otherwise valid website product synchronization.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-24-empty-pending-images.md`
- `ab_ecommerce_storefront/models/ab_product.py`

Validation:

- Existing replica catalog synchronization tests pass as part of the 49 selected replication/live-stock tests on `codex_replica_stock_20261224`.
- No user-facing strings or security grants changed.

Commit: `0cc36c17`
Author: Mohamed Fawzy
Date: 2026-12-23
Original subject: `ab_ecommerce_storefront/FIX: cancel image uploads when closing the wizard`

User-facing changes:

- Cancel unfinished image uploads when closing their wizard and preserve the existing image tooling lifecycle.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-23-image-upload-lifecycle.md`
- `ab_ecommerce_storefront/static/src/js/image_sync_upload.js`
