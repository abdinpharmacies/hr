1edb60a3e | erp19 | 2026-12-22 | ab_sales_cashier/ FIX rounding issue preventing posting lines

- Compare cashier totals against the source document at store currency precision.

Files changed:

- `ab_sales_cashier/models/journal_mirror.py`

Current changes before commit:

- Settle verified zero-value Branch sales with their original payment journal identity and no money movement.
- Keep empty payment requests pending if the source sale has not arrived, and reject empty journals for nonzero sales.

Files changed:

- `ab_sales_cashier/models/journal_mirror.py`
- `ab_sales_cashier/changelog.d/2026-12-24-zero-value-payments.md`
