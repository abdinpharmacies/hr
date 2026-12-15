be6944b5 | emadco88 | 2026-12-15 | ab_transfer/ UPD add pending_main logic from transfer window

- Enabled same-store stock reservations and preserved their request references.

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

Current changes before commit:

- Document that a Central release must be saved before it can restore
  sellable stock on Branch; the existing synchronization needs no change.
- Synchronize released quantities from Central without reapplying a credit.
- Show released pieces on the original reservation in Transfer POS.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-net-pending-release.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/receipt_return.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml
