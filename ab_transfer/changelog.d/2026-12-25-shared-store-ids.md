## Recent relevant commit

- Commit: `39ab434a`
- Author: erp19
- Date: 2026-12-24
- Original subject: ab_inventory/ UPD , accept uom 0.51 and 5.33 and 2.34 ..etc
- Pending transfer receipts retain their exact fractional quantities.

Files changed:

- ab_transfer/models/pending_reservation.py
- ab_transfer/changelog.d/2026-12-24-fractional-package-net-receipt.md

## Current changes before commit:

- Provide sender and destination store IDs with transfer status so Branch can receive without a store code lookup.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-25-shared-store-ids.md
