Historical Sales Return — Central
=================================

With the matching Branch workflow, Central accepts an audit receipt for each
new historical return without importing the original invoice or its lines.
The receipt authorizes the exact saved credits received through the normal
inventory queue. Central verifies the Branch, store, saved batch and physical
quantity. The Cashier journal links the refund to that receipt, not to an
invented sale or return document.

The existing historical invoice importer is optional. It does not import old
returns, post payments or change inventory.

From `/opt/odoo19` on Central, preflight the selected dates::

    bash custom-addons/z_tools/migrate_inventory.sh custom-addons/z_tools/servers.csv \
      --migrate-odoo-sales --from 2026-12-01 --to 2026-12-18 --dry-run

Remove `--dry-run` only when the results are reviewed and the operator is ready
to import. Dates are inclusive in `Africa/Cairo`. The operator approves
continuing between enabled servers. The script reads through a read-only
Branch Odoo shell and checks the existing replica hardware and store binding
on Central. It does not need a BConnect login or extra Branch files.

Verified invoices keep their original Branch header and line IDs and are
imported as Paid. Unverifiable totals, prices, products, or units are saved
as pending review, not as Paid. Open the invoice in **Sales → Branch Invoices**
and read **Import Warnings** (`json_message`) for the source line IDs, known
source values, and reasons. Only usable line data is copied into the invoice
lines; the source evidence retains the other data. No paid amount or line net
is inferred for a review invoice. It cannot be returned or refunded through
the historical workflow.

Existing invoices are never overwritten, and repeating the import does not
approve a review invoice. Invalid Branch identity, unauthorized stores, and
other invalid import references are still rejected.

The import creates standard Central sales records and a historical receipt
reference. Uninstalling this addon does not remove those records. The
Branch variant adds the historical-return screen and Cashier integration.
Configure Central Cashier with the same cash/wallet account references as
Branch before enabling returns. The authenticated Branch must be able to send
cashier journals. Legacy acknowledgements for already imported invoices remain
available to older Branch versions.
