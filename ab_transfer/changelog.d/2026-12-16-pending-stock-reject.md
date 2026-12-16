1d31f2aa | emadco88 | 2026-12-16 | ab_transfer/ UPD reservation logic

- Added Branch confirmation of pending reservation releases.

Files changed:

- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py

Current changes before commit:

- Let the destination Branch reject an incoming transfer without releasing the sender's hold.
- Move a rejected reservation release back to Pending Main, keeping Branch stock unchanged.
- Audit the reason and check the original snapshot and decision before applying a rejection.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-stock-reject.md
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
