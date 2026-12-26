## Recent relevant commit

- Commit: `02d92401`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_sales: map approved Branch reporting fields
- Store approved Branch invoice and return details and reload Sales Configuration action bindings safely.

Files changed: `__manifest__.py`, `changelog.d/2026-12-25-branch-reporting-payload.md`, `models/__init__.py`, `models/record_sync.py`, `models/reporting_fields.py`, `views/ab_sales_configuration.xml`.

## Current changes before commit:

- Sales Managers can browse Customers and Sales, Product Catalog, Product Sources, and Inventory Movement Schedule without new write permissions.
- Sales is no longer first in the app menu; its sequence is 101.

Files changed: `__manifest__.py`, `changelog.d/2026-12-26-sales-manager-read-access.md`, `i18n/ar.po`, `i18n/ar_001.po`, `security/ir.model.access.csv`, `security/record_rules.xml`, `views/ab_sales_configuration.xml`, `views/sales_receiver.xml`.
