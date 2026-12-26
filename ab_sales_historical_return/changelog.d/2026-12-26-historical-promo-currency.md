0fa972d52 | emad-abdin-126 | 2026-12-26 | ab_sales_historical_return/ FIX promo return

- Use verified line discounts from the original saved offer for historical refunds.

Files changed:
- `models/historical_return.py`
- `README.md`
- `changelog.d/2026-12-26-historical-promo-returns.md`

Current changes before commit:

- Reconcile sub-currency differences only when rounding the original lines reproduces the recorded gross exactly.
- Keep the stored promo discount, paid refund limit, and eligible batch checks unchanged.

Files changed:
- `models/historical_return.py`
- `README.md`
- `changelog.d/2026-12-26-historical-promo-currency.md`
