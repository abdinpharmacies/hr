501d249d | emadco88 | 2026-12-16 | ab_transfer/ FIX always show pending_store

- Added the inventory header overview to Pending Stock.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Present incoming transfers and reservation releases as receipt tables, with a scrollable POS popup.
- Confirm the displayed receipt without entering a count, while rejecting stale transfer snapshots.
- Keep purchase Reject and all existing Central staging and inventory protections.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-branch-reservation-confirmation.md
- ab_transfer/changelog.d/2026-12-16-pending-receipt-tables.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/inventory.py
- ab_transfer/models/pending_receipt.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.scss
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_window.xml
