## Recent relevant commit

- Commit: `ce5abc25`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_sales: accept shared store and receipt master IDs
- Authorize sales and inventory delivery by shared store ID and include shared master IDs in receipt batch snapshots.

Files changed:

- ab_sales/SYNC.md
- ab_sales/models/record_sync.py
- ab_sales/models/receipt_batches.py
- ab_sales/changelog.d/2026-12-25-shared-master-ids.md

## Current changes before commit:

- Add optional, read-only reporting fields on received invoice and return headers and lines without changing current payloads or requiring values on existing documents.
- Limit prescription, billing contact, insurance, and delivery instructions to system administrators.
- Add the contract and HR dependencies for the reporting relations.
- Include the module markers required by the Odoo importer on new Arabic translation entries.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/models/received_documents.py
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-25-optional-reporting-fields.md
