577480558304f4b82787b66b1a144503861b5048 | demo-erp19 | 2026-12-23 | ab_transfer: Stage zero-quantity opening batch registrations

- Let branches acknowledge staged zero-quantity opening batches without crediting stock.

Files changed:

- ab_transfer/changelog.d/2026-12-23-zero-opening-registration.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/views/transfer.xml

Current changes before commit:

- Use the shared stock revision record for stock transfer and reservation workflows while preserving store lock order.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-24-store-stock-revision.md
- ab_transfer/models/pending_reservation.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
