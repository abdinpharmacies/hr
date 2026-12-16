501d249d | emadco88 | 2026-12-16 | ab_transfer/ FIX always show pending_store

- Showed positive Pending Store balances by inventory header, including Uncategorized.

Files changed:

- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Confirm reservation releases in the destination Branch from the backend or Sales POS Pending Stock.
- Require Central acknowledgement before crediting the original Branch hold; reconcile acknowledgements without reposting stock.
- Keep pending-stage ownership on Central and count actionable release batches in POS.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-branch-reservation-confirmation.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/inventory.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
