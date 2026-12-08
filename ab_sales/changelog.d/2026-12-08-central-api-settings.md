ba261af4 | emadco88 | 2026-12-08 | ab_sales/ UPD authorize PIN sales and reconcile Branch stock shortages

Current changes before commit:

- Use the shared Sales connection settings for Sales, Cashier and operational inventory without a stock-only override.

Files changed:

- ab_sales/STOCK_LEDGER.md
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-08-central-api-settings.md
- ab_sales/models/stock_ledger.py

Live verification: The old sale and payment references were preserved. The original previously blocked Branch journal 33 was delivered by job 941331 without creating a new payment.
