b7438c3e | demo-erp19 | 2026-12-18 | z_tools/ UPD and FIX the script for multi-stores

- Use Central store assignments to stage opening and transfer stock for Branch receipt.

Files changed in that migration update:

- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_central.py
- z_tools/migrate_inventory_cli.py
- z_tools/migrate_inventory_transfer_shell.py
- z_tools/migrate_inventory_transfers.py
- z_tools/migrate_inventory_worker.py
- z_tools/servers.csv

b68b0950 | demo-erp19 | 2026-12-19 | z_tools/ UPD bill importer

- Add Import Bills to the Central migration menu and accept an inclusive date range from the command line.
- Read Odoo bills from enabled servers without a BConnect login.
- Report imported, skipped, and failed invoices per server, with a dry run and a prompt before the next server.
- Round historical unit prices to Central precision only when the verified line and bill amounts stay unchanged.

Files changed:

- z_tools/changelog.d/2026-12-19-import-odoo-bills.md
- z_tools/migrate_inventory.sh
- z_tools/migrate_inventory_central.md
- z_tools/migrate_inventory_cli.py
- z_tools/migrate_odoo_sales.py
- z_tools/migrate_odoo_sales_extract.py

Current changes before commit:

- Preserve incomplete bills and original source evidence for Central review.
- Report review bills separately from Paid imports and show line-level warnings.

Files changed:

- z_tools/changelog.d/2026-12-19-import-odoo-bills.md
- z_tools/migrate_inventory_central.md
- z_tools/migrate_odoo_sales.py
- z_tools/migrate_odoo_sales_extract.py
