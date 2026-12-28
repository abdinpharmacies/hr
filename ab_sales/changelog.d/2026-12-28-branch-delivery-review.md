9c6d6a1c0 | emadco88 | 2026-12-26 | ab_sales: track batch revisions and add shared master reads

- Added batch revision checks to preserve the recorded stock terms on Branch movements.

Files changed:
- `ab_sales/models/record_sync.py`

Current changes before commit:

- Acknowledge authorized returns and inventory rows durably when Central needs to review them. Keep verified stock movements moving and make the original review payload and reason visible under Sales → Branch Sync Review.
- An inventory movement with a unit that differs from the corrected batch is recorded for review without mirroring it. Verified movements from the same delivery continue to post.

Files changed:
- `ab_sales/__manifest__.py`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/models/record_sync.py`
- `ab_sales/views/sales_receiver.xml`
- `ab_sales/changelog.d/2026-12-28-branch-delivery-review.md`
