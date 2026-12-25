## Recent relevant commit

- Commit: `ce5abc25`
- Author: demo-erp19
- Date: 2026-12-25
- Original subject: ab_sales: accept shared store and receipt master IDs
- Authorize Branch sales by store ID and include shared IDs in receipt snapshots.

Files changed:

- ab_sales/SYNC.md
- ab_sales/models/receipt_batches.py
- ab_sales/models/record_sync.py
- ab_sales/changelog.d/2026-12-25-shared-master-ids.md

## Current changes before commit:

- Organize invoice and return reporting fields into focused tabs and add read-only line detail forms.
- Keep billing, insurance, prescription, and technical import data in administrator-only sections.
- Group Sales Configuration by purpose and add the missing shared master menus using existing permissions, without duplicating the Cashier Accounts and Job Role Mappings menus.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/views/sales_receiver.xml
- ab_sales/views/ab_sales_configuration.xml
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/changelog.d/2026-12-25-reporting-views.md
