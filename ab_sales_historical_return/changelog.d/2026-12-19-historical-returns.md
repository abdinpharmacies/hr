Current changes before commit:

- Route saved non-native bills to Historical Return without changing native return behavior.
- Validate verified Central invoices and prior Branch returns, and use the physical batch and original paid line amount.
- Make returned stock sellable only after Central acknowledges the exact restock, and settle the refund through Cashier.
- Fix the Cashier return queue so it shows verified historical returns without breaking the native return list.

Files changed:

- ab_sales_historical_return/__init__.py
- ab_sales_historical_return/__manifest__.py
- ab_sales_historical_return/README.md
- ab_sales_historical_return/models/__init__.py
- ab_sales_historical_return/models/cashier.py
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/static/src/historical_return.xml
- ab_sales_historical_return/i18n/ar.po
- ab_sales_historical_return/i18n/ar_001.po
- ab_sales_historical_return/changelog.d/2026-12-19-historical-returns.md
