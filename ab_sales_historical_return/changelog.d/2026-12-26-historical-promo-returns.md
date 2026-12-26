642041683 | emad-abdin-78 | 2026-12-25 | ab_sales_historical_return/ FIX partial return

- Match prior E-Plus partial refunds to verified original lines and retain remaining return limits.

Files changed:
- `models/historical_return.py`
- `changelog.d/legacy-partial-return-matching.md`

Current changes before commit:

- Use verified discounts from the original fixed-price or order percentage offer when historical sales lines are stored at gross prices.
- Refund only the amounts originally paid for the selected lines. Leave unknown allocations blocked, and retain existing prior-return and latest-batch checks.

Files changed:
- `models/historical_return.py`
- `README.md`
- `changelog.d/2026-12-26-historical-promo-returns.md`
