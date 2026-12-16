fcea4443 | demo-erp19 | 2026-12-15 | ab_transfer: manage pending inventory by net batch balance

- Added Central's batch staging and release actions for pending inventory.

Files changed:

- ab_transfer/README.md
- ab_transfer/models/pending_reservation.py
- ab_transfer/views/transfer.xml

Current changes before commit:

- Let authorized branches read positive net Pending Store balances grouped by the actual inventory header and batch, including movements with no header.
- Leave purchase receipt approval and reservation releases unchanged.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-store-headers.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
