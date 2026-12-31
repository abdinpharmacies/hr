# Return batches from outside the purchase invoice

Commit: `fcaaff9ffe4733757041aa55a68d1a8b3b3d180f`  
Author: hager yasser  
Date: 2026-12-26  
Subject: `feat(ab_purchase): add batch search, store-scoped returns and notice archiving`

- Added store-scoped batch search and kept invoice returns limited to their original batches.

Files changed: `models/ab_purchase_notice_header.py`, `models/ab_purchase_notice_line.py`, `models/notice_batches.py`, `views/ab_purchase_notice_header.xml`, `i18n/ar.po`, `i18n/ar_001.po` (related files).

## Current changes before commit:

- Allow credit notices to return an alternate batch from available Pending Main stock, and warn before approval.
- Require corrected notice totals and tax when purchase terms differ or cannot be verified. Use the confirmed amounts in the supplier, inventory and tax journal lines.
- Keep the existing invoice store and the invoice-only **Get All Lines** action.

Files changed:
- `models/ab_purchase_notice_header.py`
- `models/ab_purchase_notice_line.py`
- `models/notice_batches.py`
- `models_accounting/ab_purchase__notice_inherit.py`
- `views/ab_purchase_notice_header.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-30-alternate-return-batches.md`
