20f40244 | emadco88 | 2026-12-17 | ab_inventory: Share Pending Stock across the backend and POS

- Shared Pending Stock across the backend and POS.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-shared-pending-stock.md
- ab_transfer/models/inventory.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Render purchase, transfer, reservation, and standalone actions in the shared header view.
- Compute only selling quotes from the existing store-scoped receipt data; leave unavailable prices blank.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-pending-stock-cards.md
- ab_transfer/models/__init__.py
- ab_transfer/models/pending_receipt.py
- ab_transfer/models/pending_stock_display.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml
