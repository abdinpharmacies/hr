b8c4aef9 | demo-erp19 | 2026-12-16 | z_tools/migrate_inventory script update working

- Keep the guarded Central-first opening stock import and exact-run recovery.

Files changed:

- z_tools/changelog.d/2026-12-16-central-inventory-migration.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_central.py
- z_tools/migrate_inventory_worker.py

Current changes before commit:

- Run opening stock or pending transfers from a menu or a single migration option.
- Stage one standalone Pending Store receipt per sent BConnect transfer and skip exact reruns.
- Keep the original opening-stock checks and move source credentials out of the launcher.

Files changed:

- z_tools/changelog.d/2026-12-17-pending-transfer-migration.md
- z_tools/migrate_inventory.sh
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_central.py
- z_tools/migrate_inventory_cli.py
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py
