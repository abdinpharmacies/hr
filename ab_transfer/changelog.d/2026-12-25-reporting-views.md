## Recent relevant commit

- Commit: `e44ed70a`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_transfer: include shared store IDs in transfer status
- Expose store IDs in incoming transfer status.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/changelog.d/2026-12-25-shared-store-ids.md

## Current changes before commit:

- Present transfer items, shipment, and source references in separate tabs.
- Add read-only line details for batches, quantities, amounts, and discrepancies without changing receipt actions or cost access.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/views/transfer.xml
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/changelog.d/2026-12-25-reporting-views.md
