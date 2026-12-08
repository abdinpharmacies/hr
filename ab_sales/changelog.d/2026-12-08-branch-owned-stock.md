## Current changes before commit:

- Allow a reconciled store to activate Branch-owned stock and use local saved
  movements for sales, returns, and shortages.
- Queue numbered stock events in the posting transaction and replay them in
  order instead of waiting for Central at checkout.
- Show local balances and the origin and age of Central or cached remote balances.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/models/{__init__.py,local_stock.py,ab_sales_inventory_report.py,ab_sales_pos_api.py,offline_sales.py,stock_ledger.py,store_totals.py}`
- `ab_sales/static/src/pos/{pos_action.js,store_totals_dialog.js,store_totals_dialog.xml}`
- `ab_sales/views/product_store_balance_qweb.xml`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/changelog.d/2026-12-08-branch-owned-stock.md`
