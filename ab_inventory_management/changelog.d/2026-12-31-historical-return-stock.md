## 3412a37f1 — emadco88 — 2026-12-26

ab_inventory_management: support batch recount corrections

- Added return quantity validation for stock movements associated with batch corrections.

Files changed (relevant here): `models/quarantine.py`.

## Current changes before commit:

- Post historical return stock from the accepted sync receipt without requiring a Central return line.
- Continue to enforce batch holds and preserve return-line validation for native returns.

Files changed:
- `models/quarantine.py`
- `changelog.d/2026-12-31-historical-return-stock.md`
