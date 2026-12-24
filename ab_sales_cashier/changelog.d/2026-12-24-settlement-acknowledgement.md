1edb60a3e | erp19 | 2026-12-22 | ab_sales_cashier/ FIX rounding issue preventing posting lines

- Compare cashier journal totals and document amounts at the store currency precision.

Files changed:

- `ab_sales_cashier/models/journal_mirror.py`

Current changes before commit:

- Return a separate `settlement_state` for Branch payments and refunds, including idempotent replays.
- Return a `settlement_reason` when the document is missing or needs review; preserve the existing journal acknowledgement fields and warnings.
- Leave opening and handover acknowledgements unchanged.

Files changed:

- `ab_sales_cashier/models/journal_mirror.py`
- `ab_sales_cashier/changelog.d/2026-12-24-settlement-acknowledgement.md`
