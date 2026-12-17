19a8a27a | demo-erp19 | 2026-12-16 | ab_transfer: post rejected transfers as pending return receipts

- Keep rejected stock in the linked return receipt workflow.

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
