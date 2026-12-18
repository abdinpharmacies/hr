80c932f9 | demo-erp19 | 2026-12-18 | z_tools/ UPD fix migrate transfers

- Match pending transfers to the sending batch price without overriding conflicting stock data.

Files changed:

- z_tools/changelog.d/2026-12-17-transfer-batch-prices.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py

Current changes before commit:

- Select opening and pending transfer destinations from Central's allowed stores and verify their Branch mapping.
- Stage new opening stock as Pending Store for Branch receipt; leave matching legacy opening imports unchanged.
- Keep transfers as Pending Store, with transfer eligibility checked before staging.
- Flush Odoo's opening-stock status update before checking the staged movements in PostgreSQL.

Files changed:

- z_tools/changelog.d/2026-12-18-opening-pending-stock.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_central.py
- z_tools/migrate_inventory_cli.py
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py
