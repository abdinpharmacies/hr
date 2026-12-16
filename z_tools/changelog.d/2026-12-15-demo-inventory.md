Commit: `49ac61a9`
Author: `emadco88`
Date: 2026-12-15
Subject: `z_tools/migrate_inventory NEW for migrate inventory`

- Add a standalone, one-time SQL Server demo stock import that stages Branch inventory through Odoo.
- Export a private handoff for manual Central posting and batch linking without changing the upgrade script.

Files changed:

- `z_tools/migrate_inventory.sh`
- `z_tools/migrate_inventory.md`
- `z_tools/changelog.d/2026-12-15-demo-inventory.md`

Current changes before commit:

- Select inventory from the active SQL Server store and stage it for the matching Odoo store.
- Stop before staging when no positive inventory is returned or the destination store is not unique.

Files changed:

- `z_tools/migrate_inventory.sh`
- `z_tools/migrate_inventory.md`
- `z_tools/changelog.d/2026-12-15-demo-inventory.md`
