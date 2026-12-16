a567aa3c | Hossam Elsheikh | 2026-12-15 | ab_sales/ UPD Retain purchase invoice numbers for receipt returns

Current changes before commit:

- Allocate and return fractional pieces when the inventory reports support decimals; otherwise retain whole-piece posting.
- Keep whole-piece movement payloads in their existing format for Central.

Files changed:

- ab_sales/models/record_sync.py
- ab_sales/models/stock_ledger.py
- ab_sales/changelog.d/2026-12-16-fractional-pieces.md
