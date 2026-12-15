0c78a252 | Hossam Elsheikh | 2026-12-15 | ab_transfer/ FEAT Return stock from purchase receipts and issue slips

- Added receipt search and stock returns to the configured Central store.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-receipt-returns.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/receipt_return.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

Current changes before commit:

- Add batches from multiple saved receipts to the transfer draft, keeping the
  original batch and starting quantities at zero. Exclude unused imported lines
  from ordinary transfers.
- Enable same-store reservations when Central supports them. Reserve stock
  immediately on Branch, retry the original request after an interruption, and
  convert the hold to a saved debit without a second deduction.
- Show reservations in Outgoing and allow an unused reservation to be released.
  Leave the existing inter-store and configured receipt-return routes intact.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-previous-receipt-picker.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/inventory.py
- ab_transfer/models/receipt_return.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
