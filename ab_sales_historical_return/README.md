Historical Sales Return — Central importer
============================================================

This Central addon installs with `ab_sales` only. It imports paid non-native
Branch invoice references into the existing sales tables. It does not import
old returns, create payments, change inventory, or enable a Branch return
button by itself.

From `/opt/odoo19` on Central, preflight the selected dates::

    bash custom-addons/z_tools/migrate_inventory.sh custom-addons/z_tools/servers.csv \
      --migrate-odoo-sales --from 2026-12-01 --to 2026-12-18 --dry-run

Remove `--dry-run` only when the results are reviewed and the operator is ready
to import. Dates are inclusive in `Africa/Cairo`. The operator approves
continuing between enabled servers. The script reads through a read-only
Branch Odoo shell and checks the existing replica hardware and store binding
on Central. It does not need a BConnect login or extra Branch files.

Paid invoices keep their original Branch header and line IDs. Exact matches
are skipped; differing totals, dates, units, missing lines, and records that
are not Paid are reported without overwriting them. Ambiguous discounts and
missing original product/unit data on Branch are reported for review.

The import creates standard Central sales records and a historical receipt
reference. Uninstalling this addon does not remove those records. The
Branch variant adds the historical-return screen and Cashier integration.
Configure Central Cashier with the same cash/wallet account references as
Branch before enabling returns. The authenticated Branch must be able to
send cashier journals, and Central revalidates the selected stock batch
and physical quantity before Branch posts stock.
