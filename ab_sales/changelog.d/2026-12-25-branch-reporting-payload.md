## Recent relevant commit

- Commit: `09ab66e9`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_sales: add reporting fields and organize sales views
- Added optional invoice and return reporting fields and organized their views.

Files changed: `__manifest__.py`, `models/received_documents.py`, `views/ab_sales_configuration.xml`, `views/sales_receiver.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-25-optional-reporting-fields.md`, `changelog.d/2026-12-25-reporting-views.md`.

## Current changes before commit:

- Map the approved optional snapshots on received invoices and returns, checking shared IDs and preserving existing retry identities.
- Derive company and currency from the authorized store and store the delivery flag and return price already on the wire.
- Store the delivery flag only on the invoice field, without duplicating it in reporting metadata. Existing receipts are unchanged.
- Reload the Sales Configuration view bindings without inserting duplicate action/view modes on upgrade.

Files changed: `__manifest__.py`, `models/__init__.py`, `models/reporting_fields.py`, `models/record_sync.py`, `views/ab_sales_configuration.xml`, `changelog.d/2026-12-25-branch-reporting-payload.md`.
