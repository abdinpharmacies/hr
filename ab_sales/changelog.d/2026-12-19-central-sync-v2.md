Current changes before commit:

- Route versioned Branch operations through one Central sync entry point while keeping existing acknowledgments.
- Retain source values and warnings for optional fields without weakening required validation.

Files changed:

- ab_sales/SYNC.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-19-central-sync-v2.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/received_documents.py
- ab_sales/models/record_sync.py
- ab_sales/models/sales_metadata.py
