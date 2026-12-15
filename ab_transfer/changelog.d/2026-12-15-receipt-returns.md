835bd15c | Hossam Elsheikh | 2026-12-15 | ab_transfer/ Clicking an Inventory Headers row now opens a read-only detail form showing references, store information, receipt status, pending counts, and audit details.

- Added detail views for inventory headers and movements.

Files changed:

- ab_transfer/changelog.d/2026-12-15-inventory-header-details.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/views/transfer.xml

Current changes before commit:

- Find a purchase receipt or received stock transfer by date or document number. Return selected pieces with independent receipt-line and stock limits.
- Reserve confirmed quantities immediately and preserve the original return in Outgoing for scheduled or manual retry.
- Preserve receipt allocations on the inventory header through Central receipt and cancellation.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-receipt-returns.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/receipt_return.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

Verified in an isolated Odoo 19 database: targeted upgrade, receipt searches,
store access, shared batches, concurrent confirmation, offline reservation,
idempotent retry, receipt reconciliation, and Arabic frontend translations.
