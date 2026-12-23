## 60bb3163ef211f186cf4691df6b5a9c8cbfbc40a - Alhassan Hossny - 2026-12-20

Original commit subject: ab_sales/fix: refresh native bills independently of historical Branch connections

- Keep Call Center bill status refresh independent of historical Branch connections.

Files changed:
- ab_sales/models/local_bills.py

## Current changes before commit:

- Allow the Return popup to discard a Call Center return draft only while it has not been submitted or assigned Branch or refund IDs.
- Preserve saved and submitted returns when the popup closes.

Files changed:
- ab_sales/models/ab_sales_return_ui_api.py
- ab_sales/models/local_bills.py
