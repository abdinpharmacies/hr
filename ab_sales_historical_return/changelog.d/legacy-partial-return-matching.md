211e3ec64 | hager yasser | 2026-12-24 | ab_sales_historical_return/FIX: FIX save zero-cash contract returns after Central confirmation

- Save eligible verified zero-cash contract returns after Central acknowledgement without a cashier posting.

Files changed:
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/changelog.d/2026-12-24-zero-cash-contract-returns.md

Current changes before commit:

- Count prior saved E-Plus refunds and quantities when their invoice, store, product and quantity evidence identifies a single original sale line, ignoring only unselected zero-quantity rows.
- Keep unresolved history blocked and enforce the same remaining limits in preview and submission without rewriting the original return.

Files changed:
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/changelog.d/legacy-partial-return-matching.md
