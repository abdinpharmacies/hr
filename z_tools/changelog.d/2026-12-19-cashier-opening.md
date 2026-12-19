ce534815 | demo-erp19 | 2026-12-19 | z_tools/ UPD bill importer

- Distinguish reference bills imported for review from verified paid bills.

Files changed:

- z_tools/changelog.d/2026-12-19-import-odoo-bills.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_odoo_sales.py
- z_tools/migrate_odoo_sales_extract.py

Current changes before commit:

- Add a BConnect cash and treasury opening option that visits every enabled Branch and asks for store selection only when there is more than one.
- Warn and continue on missing or duplicate source rows; offer retry, skip, or quit when a connection fails.
- Require one active BConnect row per type and match the destination cashier accounts by code and type.
- Accept BConnect type codes returned by ODBC as text as well as numbers.
- Append both balances as one Branch opening even when a store already has posted entries, preserving the open shift and normal synchronization.
- Show current, added, and resulting balances before posting, and prevent duplicate imports on retry.
- Post automatically after selection and validation unless `--dry-run` is set.
- Round sub-cent source balances to the nearest cent and retain the original amounts for preview and audit.

Files changed:

- z_tools/changelog.d/2026-12-19-cashier-opening.md
- z_tools/migrate_cashier_opening.py
- z_tools/migrate_inventory.sh
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_cli.py
