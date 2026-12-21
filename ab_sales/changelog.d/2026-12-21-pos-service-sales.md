14d97d39 | emadco88 | 2026-12-19 | ab_sales FIX code=0 and always use large UoM

- Show the current product code on sales returns and hide the legacy E-Plus item ID.

Files changed:

- ab_sales/changelog.d/2026-12-19-return-product-code.md
- ab_sales/models/ab_sales_return_line.py
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/views/ab_sales_return.xml
- ab_sales/views/ab_sales_return_line.xml

Current changes before commit:

- Sell services without stock or a shortage reason, including on restored drafts and mixed bills.
- Include services in totals, cashier payments and Central sale documents. Only physical items consume stock or require shortage reconciliation.
- Update the positive quantity message in English and both Arabic catalogs.

Files changed:

- ab_sales/changelog.d/2026-12-21-pos-service-sales.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_header.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/views/ab_sales_unavailable_reason_required_views.xml

Verification:

- The Odoo 19 upgrade and isolated transaction checks passed for service sales, physical shortages, mixed bills, cashier settlement, reconciliation and denied access. Tests simulated authenticated sessions and Central replies.
- POS submission and form visibility checks passed in Node with Odoo's expression evaluator. Both catalogs passed msgfmt and the Arabic POS action and quantity message were verified at runtime.
