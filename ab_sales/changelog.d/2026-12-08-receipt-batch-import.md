## Current changes before commit:

- Use `ab_product_source.res_id` as the sole indexed mapping to Central
  batches. Keep inventory movements linked to local batch records.
- Import missing batch definitions during purchase receipt. Refresh unused
  definitions without changing batches referenced by stock movements.
- Keep imported metadata separate from stock posting: Central still confirms
  the original receipt before Branch inventory increases.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/models/{__init__.py,receipt_batches.py,stock_ledger.py}`
- `ab_sales/views/stock_ledger.xml`
- `ab_sales/changelog.d/2026-12-08-receipt-batch-import.md`
