eeaef49c | Hossam Elsheikh | 2026-12-15 | ab_transfer/ FEAT Receive Branch returns into pending_mai

- Added receipt returns to a configured Central destination.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-receipt-returns.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/views/transfer.xml

Current changes before commit:

- Reserve stock in the sending store, with one saved debit and one pending
  credit per batch. Journal retries and allow unused reservations to be released.
- Let purchase notices select the original saved invoice and measure pending
  stock in the matching store.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-same-store-reservations.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/inventory.py
- ab_transfer/models/reservation.py
- ab_transfer/views/transfer.xml
