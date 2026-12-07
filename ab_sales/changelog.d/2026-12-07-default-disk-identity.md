`eb666a45` | emadco88 | 2026-12-07 | ab_sales/ UPD use hdd serial as sales_origin

## Current changes before commit:

- Make the live internal disk identity the default for Sales, Cashier, and Transfers.
- Leave the saved destination on existing queued requests unchanged; reconcile them before restarting on the new identity.

Files changed:

- `ab_sales/models/offline_inventory.py`
- `ab_sales/models/stock_ledger.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/changelog.d/2026-12-07-default-disk-identity.md`
