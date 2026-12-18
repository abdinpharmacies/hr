80c932f9 | demo-erp19 | 2026-12-18 | z_tools/ UPD fix migrate transfers

- Match pending transfers to source batch prices and keep conflicting prices blocked.

Files changed:

- z_tools/changelog.d/2026-12-17-transfer-batch-prices.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py

Current changes before commit:

- Use an empty batch expiry date for opening stock and pending transfers without requiring the optional Stock Integration column.
- Continue checking the saved expiry date and conversion fields when resuming an opening-stock import.
- Keep replica store assignments and active-store checks without requiring the store's sales flag for migration.

Files changed:

- z_tools/changelog.d/2026-12-18-migration-expiry.md
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_worker.py
