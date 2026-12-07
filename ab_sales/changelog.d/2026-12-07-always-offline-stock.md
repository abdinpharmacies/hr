## Current changes before commit:

- Use the Sales ledger for authorized Branch stores without a store switch.
- Allow offline posting from verified local stock during a Central outage.
  Keep authorization denials separate from outages.
- Remove the obsolete stock setup badge and store switches. Retain technical
  compatibility fields for validation of previously installed views during upgrade.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/models/{ab_sales_pos_api.py,stock_ledger.py}`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/views/stock_ledger.xml`
- `ab_sales/changelog.d/2026-12-07-always-offline-stock.md`
