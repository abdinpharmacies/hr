## Current changes before commit:

- Use the product's default price when there are no sellable batches.
- Show zero stock for the fallback price and keep the verified-stock check
  for posting the sale. Existing in-stock batch prices remain unchanged.

Files changed:

- `ab_sales/__manifest__.py`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/changelog.d/2026-12-07-catalog-price-without-stock.md`
