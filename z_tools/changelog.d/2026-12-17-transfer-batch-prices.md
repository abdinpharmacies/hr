450f9a32 | demo-erp19 | 2026-12-17 | z_tools/migrate_inventory scripts --migrate-stock --migrate-transfers

- Added the Central stock and pending-transfer launcher.

Files changed:

- z_tools/changelog.d/2026-12-17-pending-transfer-migration.md
- z_tools/migrate_inventory.sh
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_central.py
- z_tools/migrate_inventory_cli.py
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py

Current changes before commit:

- Read the exact sending batch price for each BConnect transfer detail.
- Use recorded largest-unit transfer prices when the source batch has disappeared.
- Keep conflicting batch prices blocked without changing stock or tax policy.
- Use the Odoo shell cursor’s bulk insert method when staging receipts.
- Compare exact decimal quantities during transfer checks and reruns.

Files changed:

- z_tools/changelog.d/2026-12-17-transfer-batch-prices.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py
