bb8574dc | emadco88 | 2026-12-16 | ab_transfer/ UPD fix view

- Styled and made the Pending Stock receipt tables scrollable.

Files changed:

- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Add Reject with a reason to incoming transfers and reservation releases in both Pending Stock screens.
- Preserve count-free receipts, Central approval, and the original sender hold or Branch stock balance on rejection.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-stock-reject.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
