Current changes before commit:

- Import confirmed paid Branch invoices and original lines as immutable historical references.
- Skip verified existing invoices and report conflicts without overwriting them.
- Keep stock, refunds, payments, and old return documents out of the import.
- Confirm verified paid references and exact batch quantities for the Branch return workflow.

Files changed:

- ab_sales_historical_return/__init__.py
- ab_sales_historical_return/__manifest__.py
- ab_sales_historical_return/README.md
- ab_sales_historical_return/i18n/ar.po
- ab_sales_historical_return/i18n/ar_001.po
- ab_sales_historical_return/models/__init__.py
- ab_sales_historical_return/models/historical_sales.py
- ab_sales_historical_return/changelog.d/2026-12-19-central-import.md
