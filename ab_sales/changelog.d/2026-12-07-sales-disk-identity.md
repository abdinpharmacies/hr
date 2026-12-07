## Current changes before commit:

- Support opting into the locally detected internal disk serial for the Central
  Sales connection without changing Odoo's database UUID.
- Refresh the displayed disk serial without trusting a value from a restored
  database. Keep existing UUID clients and queued destinations unchanged
  unless an administrator switches the connection to disk mode.

Files changed:

- `ab_sales/models/{offline_inventory.py,stock_ledger.py}`
- `ab_sales/sales_hardware.py`
- `ab_sales/STOCK_LEDGER.md`
- `ab_sales/i18n/{ar.po,ar_001.po}`
- `ab_sales/changelog.d/2026-12-07-sales-disk-identity.md`
