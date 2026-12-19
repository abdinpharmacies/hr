Current changes before commit:

- Use the product's largest configured unit when previewing and submitting new historical returns.
- Preserve the original paid amount, prior returns, and physical batch quantities when converting units.

Files changed:

- ab_sales_historical_return/changelog.d/2026-12-19-largest-return-unit.md
- ab_sales_historical_return/models/historical_return.py
