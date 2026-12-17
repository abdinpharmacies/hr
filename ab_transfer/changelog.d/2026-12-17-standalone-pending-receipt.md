501d249d | emadco88 | 2026-12-16 | ab_transfer/ FIX always show pending_store

- List positive Central Pending Store balances by inventory header and batch.

Files changed:

- ab_transfer/models/workflow.py

Current changes before commit:

- Allow the destination store’s existing receiver to confirm verified standalone Pending Store stock.
- Keep purchase, transfer, and reservation approvals unchanged and retry interrupted receipts without double-posting.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-standalone-pending-receipt.md
- ab_transfer/models/__init__.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
