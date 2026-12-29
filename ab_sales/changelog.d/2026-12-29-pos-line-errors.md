60aaeac8 | emadco88 | 2026-12-28 | feat(ab_sales): implement batch-aware POS selling and stock distribution

- Validate selected price and stock groups when submitting a POS bill.

Files changed:
- `ab_sales/models/stock_ledger.py`
- `ab_sales/static/src/pos/pos_action.js`

Current changes before commit:

- Identify the affected product by code and name in POS stock-group, price, unit, quantity, and shortage errors.
- Identify the affected product when POS detects a missing quantity or stale stock group before submitting.

Files changed:
- `ab_sales/changelog.d/2026-12-29-pos-line-errors.md`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/models/ab_product_inherit.py`
- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/static/src/pos/pos_action.js`
