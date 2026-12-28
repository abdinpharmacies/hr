db4c2f580 | hager yasser | 2026-12-24 | ab_sales_historical_return: FIX accept zero-cash returns with stock

- Allowed verified zero-cash historical returns that contain stock movements.

Files changed:
- `ab_sales_historical_return/models/historical_sales.py`

Current changes before commit:

- Resolve numeric store IDs and legacy store codes through the same authorized lookup for inventory batches containing return movements.

Files changed:
- `ab_sales_historical_return/__manifest__.py`
- `ab_sales_historical_return/models/historical_sales.py`
- `ab_sales_historical_return/changelog.d/2026-12-28-branch-delivery-review.md`
