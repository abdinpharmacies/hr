8c69ed92 | demo-erp19 | 2026-12-09 | ab_sales/ UPD add ab_employee_access to include employee roles on central

Current changes before commit:

- Receive submitted sales and returns independently of stock movements and use the approved Branch identity for returns.
- Mirror saved sales and return movements by their original Branch identity. Stop accepting new stock-sale cancellations.

Files changed:

- ab_sales/STOCK_LEDGER.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-09-branch-movement-origin.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/__init__.py
- ab_sales/models/received_documents.py
- ab_sales/models/receiver.py
- ab_sales/models/record_sync.py
