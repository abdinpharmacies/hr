# Demo inventory seed

Run once from `proxmox-3` against an empty demo store in `abdin_replica19`.
SQL Server must have exactly one row in `store` with `activated = 1`. The
script selects positive inventory for that store and uses its E+ serial to
find the matching Odoo store. It stops before staging if there are no
positive quantities or the serial does not match exactly one Odoo store.
It is not part of `upgrade_script.sh` and does not check whether the store
is empty or protect against a second run.

1. Confirm the selected demo store has no inventory to merge on Branch or Central.
   Make a private copy of `migrate_inventory.sh` outside the checkout (mode
   `0700`). Edit `MSSQL_PASSWORD` in that copy; do not commit it. The source
   is `repl` on `196.219.103.211`, database `genius`. Use the rotated password.
   If needed, set `MSSQL_TLS_HOSTNAME` to the name on the SQL Server certificate.
2. Review the configuration before running. Both source prices must be for
   `PRICE_UNIT_FIELD` (default: the product's large unit). The query returns
   quantities in pieces and no expiry date; the default leaves expiry blank.
   Configure the Odoo tax names for every raw `sell_tax` amount, using a
   per-product override if needed. Zero maps to `Exempt` by default. The
   script does not interpret a tax amount as a percentage.
3. Run the private copy on `proxmox-3`. It uses the Odoo shell as `odoo19`
   with local PostgreSQL peer auth. It stages one pending Branch movement per
   source row, stores the new local batch ID on that movement, and writes a
   private handoff CSV in `/opt/odoo19`. Branch batch IDs are not Central IDs:
   `ab_product_source.res_id` is unset, and `ab_inventory.res_id` is `0`.
4. Manually post the same snapshot through Central's Opening Balance
   workflow on `vps-demo-erp19`. Fill the `central_source_id` column with
   Central's `ab_product_source.id` for each row. Use the handoff row to
   distinguish multiple batches for one product.
5. Manually set Branch `ab_product_source.res_id` from the completed handoff.
   Verify quantities, prices, taxes, and units, then release the staged
   movements through the normal pending-to-saved transitions. Leave their
   `ab_inventory.res_id` at `0` and do not queue these movements for delivery
   to Central. Verify saved balances and POS availability afterward.

If the outcome is uncertain or only a `.pending.csv` exists, check Branch for
the printed run reference before proceeding. Do not retry blindly. A completed
CSV contains inventory and pricing data; keep it out of Git.

No addon upgrade or service restart is needed.
