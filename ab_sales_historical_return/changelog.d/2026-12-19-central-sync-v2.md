Current changes before commit:

- Keep historical review bills blocked for returns while allowing verified bills that have only optional warnings.
- Pass optional inventory evidence through the existing historical stock acknowledgment checks.

Files changed:

- ab_sales_historical_return/__manifest__.py
- ab_sales_historical_return/changelog.d/2026-12-19-central-sync-v2.md
- ab_sales_historical_return/models/historical_sales.py
