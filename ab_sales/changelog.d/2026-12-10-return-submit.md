2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

Current changes before commit:

- Restore the green Submit button on draft sales returns so the salesperson can send the return to the cashier.
- Use the same PIN-protected return window from the original invoice, without sending the return to E-Plus.

Files changed:

- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-10-return-submit.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/stock_ledger.py
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.js
- ab_sales/static/src/sales_return/ab_sales_return_ui_api.xml
