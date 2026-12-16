23dc5fd6 | Hossam Elsheikh | 2026-12-14 | ab_sales/UPD: Require Purchase Approval to release purchase invoices to branch stores

Current changes before commit:

- Accept fractional inventory movements from Branch with the existing scope and replay checks.
- Keep whole-piece stock and receipt payloads compatible with existing Branch releases.

Files changed:

- ab_sales/models/local_stock.py
- ab_sales/models/receiver.py
- ab_sales/models/record_sync.py
- ab_sales/changelog.d/2026-12-16-fractional-pieces.md
