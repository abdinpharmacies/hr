272133ea | hager yasser | 2026-12-22 | ab_sales_historical_return/FEAT:  automate batch selection and financial-only refunds

- Added automatic historical batch selection and financial-only refunds.

Files changed:
- ab_sales_historical_return/README.md
- ab_sales_historical_return/changelog.d/2026-12-22-automatic-return-allocation.md
- ab_sales_historical_return/i18n/ar.po
- ab_sales_historical_return/i18n/ar_001.po
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/static/src/historical_return.xml

Current changes before commit:

- Verify the paid invoice on Branch without a Central import.
- Commit the return and verified stock credits together, queue the saved movements, and keep Cashier refund gating on the new return acknowledgment.

Files changed:
- ab_sales_historical_return/README.md
- ab_sales_historical_return/changelog.d/2026-12-22-local-historical-return.md
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/static/src/historical_return.xml
