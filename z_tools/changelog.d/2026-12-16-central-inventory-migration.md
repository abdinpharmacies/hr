Commit: `026b1108`
Author: `demo-erp19`
Date: 2026-12-16
Subject: `z_tools/migrate_inventory.sh UPD`

- Update the existing migration source connection settings.

Files changed:

- `z_tools/migrate_inventory.sh`

Commit: `68e2ca19`
Author: `demo-erp19`
Date: 2026-12-16
Subject: `z_tools/servers.csv NEW targeted servers for migration`

- Add the registry of BConnect source servers and Branch Odoo destinations.

Files changed:

- `z_tools/servers.csv`

Current changes before commit:

- Capture and reuse a private E+ inventory snapshot for all active stores on each enabled source.
- Preflight and migrate per store on Central and then Branch, preserving Central batch references and allowing same-run recovery without a duplicate write.
- Preserve exact decimal pieces, use verified Exempt tax when no explicit mapping exists, and audit rows skipped for missing active products.
- Block fractional writes while inventory reports would truncate them, and document the live pilot results.
- Record the successful decimal report verification in the pilot runbook.
- Set below-cost selling prices to mapped tax-inclusive cost plus 0.01 and audit each adjustment before passing the same price to Branch.

Files changed:

- `z_tools/migrate_inventory_central.py`
- `z_tools/migrate_inventory_worker.py`
- `z_tools/migrate_inventory_central.md`
- `z_tools/changelog.d/2026-12-16-central-inventory-migration.md`
