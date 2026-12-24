c3b2e09b00069140f83e93170c8616b1105179c6 | emadco88 | 2026-12-23 | ab_sales/ add is_delivery and remove ab_doctor constrians

- Preserve the delivery indicator on received branch sales.

Files changed:

- ab_sales/models/doctor.py
- ab_sales/models/received_documents.py

Current changes before commit:

- Advance the per-store stock revision without rewriting the store record, so employee access can reference the store while branch sales and stock synchronize.
- Keep existing store locking compatible with older stock workflows and retain stale-transaction detection on the dedicated revision record.
- Make revision records read-only for Settings administrators.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-24-store-stock-revision.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/local_stock.py
- ab_sales/models/receiver.py
- ab_sales/models/record_sync.py
- ab_sales/models/stock_revision.py
- ab_sales/security/ir.model.access.csv
