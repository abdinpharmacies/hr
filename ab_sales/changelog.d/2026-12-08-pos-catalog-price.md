## Current changes before commit:

- Keep priced POS choices stable during stock refreshes.
- Offer the highest catalog price when applicable and deduct from the
  highest sellable batch price without changing the customer's billed price.
- Share stock quantities between choices that deduct from the same price
  group; do not silently deduct from a lower-priced group.

Files changed:

- `ab_sales/models/stock_ledger.py`
- `ab_sales/static/src/pos/{pos_action.js,pos_action.xml}`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/changelog.d/2026-12-08-pos-catalog-price.md`
