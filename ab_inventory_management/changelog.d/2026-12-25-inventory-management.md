# Current changes before commit:

- Persist Central batch holds locally and preserve their version ordering through refresh and retry.
- Exclude held stock from sales availability and block ordinary held-batch transfers and stock credits.
- Add the Batch Holds dialog to POS Transfers for authorized counts, discrepancies, and reservations.
- Acknowledge corrected receipts to Central after the local credit has been applied.

- Reconcile Central-approved cancellation through the existing reservation outbox.
- Route physical customer returns of held batches to quarantine, count them against prior returns, and sync them with their original movement identity.

- Show approved disposals in POS Batch Holds and record the store evidence reference.
- Apply the quarantine deduction with the corrected receipt or recover it from Central after a lost disposal acknowledgement.

Files changed:

- `__init__.py`
- `__manifest__.py`
- `changelog.d/2026-12-25-inventory-management.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/disposition.py`
- `models/holds.py`
- `models/quarantine.py`
- `models/stock.py`
- `security/ir.model.access.csv`
- `static/src/batch_holds.js`
- `static/src/batch_holds.xml`

Development verification passed on a disposable Odoo 19 database for stale hold versions, offline persistence, stock exclusion, held-batch credit rejection, approval permissions, Arabic POS labels, and asset registration.

The loopback HTTPS test exercised Branch transfer RPCs with a fixture POS employee session and verified recovery after Central committed before a response was lost.

The disposable HTTPS rehearsal used a fixture POS employee session and verified dispatch permission for disposal, lost response recovery, and one corrected resale credit.
