## Current changes before commit:

- Submit bills with stock shortages and a reason. Reserve only verified pieces.
- Keep the bill and collected payment on Branch until an authorized user
  reconciles the missing pieces at the billed price.
- Expose the reconciliation filter and action in Bills. Let administrators
  cancel unpaid shortages and release their reservations.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/static/src/pos/pos_action.js`
- `ab_sales/views/{sales_header.xml,stock_ledger.xml}`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/changelog.d/2026-12-07-reconcile-stock-shortages.md`
