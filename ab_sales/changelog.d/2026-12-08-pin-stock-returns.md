43377f1a | emadco88 | 2026-12-08 | ab_sales/ UPD rename Central connection parameters and update upgrade tooling

Current changes before commit:

- Authorize POS return posting using the employee workflow instead of a Sales Stock Operator group check.
- Use saved Branch movements from the original sale and prior returns to restrict batch selection and returnable quantity.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-pin-stock-returns.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
- ab_sales/views/sales_header.xml
- ab_sales/views/stock_ledger.xml

Live verification: employee 164 posted the existing one-box return 17102
from sale 217105 without Sales Stock Operator. Branch saved movement 77
added one piece in batch 2820280 (488 to 489). Central accepted it as return
2, receipt 93 and movement 83. An authorized repeat did not add a second
movement. No cashier refund was posted.
