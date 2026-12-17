734d3b9e | emadco88 | 2026-12-17 | ab_transfer: Receive standalone pending stock at the destination store

- Receive verified standalone pending stock at the destination store.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-standalone-pending-receipt.md
- ab_transfer/models/__init__.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Read pending stock by inventory header while keeping purchase, transfer, and reservation posting separate.
- Enable the same pending stock view and standalone receipt in the backend and POS.
- Count eligible POS receipts and preserve the original confirmation on retry.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-shared-pending-stock.md
- ab_transfer/models/inventory.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
