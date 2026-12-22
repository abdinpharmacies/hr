620a699b | demo-erp19 | 2026-12-19 | MAJOR UPD add json_metadata and json_message to synced headers

- Aligned historical invoices with the synced metadata and warning fields.

Files changed:
- ab_sales_historical_return/__manifest__.py
- ab_sales_historical_return/changelog.d/2026-12-19-central-sync-v2.md
- ab_sales_historical_return/models/historical_sales.py

Current changes before commit:

- Receive new historical returns as audit receipts and validate their stock through the existing inventory queue without importing original invoices.

Files changed:
- ab_sales_historical_return/README.md
- ab_sales_historical_return/changelog.d/2026-12-22-historical-return-receipts.md
- ab_sales_historical_return/models/historical_sales.py
