6dc14c58 | demo-erp19 | 2026-12-17 | ab_transfer: Receive standalone pending stock at the destination store

- Receive verified standalone pending stock at the destination store.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-standalone-pending-receipt.md
- ab_transfer/models/__init__.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py

Current changes before commit:

- Read pending stock by inventory header while keeping purchase, transfer, and reservation posting separate.
- Confirm only the selected standalone lines, including later entries under a previously used header.
- Keep older Branch clients compatible with the existing inventory overview.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-shared-pending-stock.md
- ab_transfer/models/inventory.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
