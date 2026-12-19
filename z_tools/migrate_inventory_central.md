# BConnect inventory migration

Run on `vps-demo-erp19` (hostname `demo-erp`) from the SSH checkout
`/opt/odoo19/custom-addons`. Central Odoo database: `erp19`.

```bash
cd /opt/odoo19/custom-addons/z_tools
bash migrate_inventory.sh servers.csv
bash migrate_inventory.sh servers.csv --migrate-stock
bash migrate_inventory.sh servers.csv --migrate-transfer
```

With no option, choose **Migrate Stock (item_class_store)** or **Migrate Pending
Transfers (Store_Trans_h)**. Both modes use every enabled row in `servers.csv`;
there is no pilot, Branch picker, or store picker.

## Configuration

The existing CSV columns are `enabled,bconnect_branch_ip,ssh_alias,branch_odoo_db`.
Use the SQL Server IP separately from the Odoo SSH alias. Only enable verified
Branch entries. Central's Allowed Sales Stores determine destinations. The Branch
must report the same store mapping and the Central standalone receipt workflow
must be installed. The script uses noninteractive SSH with host-key verification and
the existing Odoo OS user; no files are installed on Branch.

Keep BConnect settings in the operator-owned mode-0600 file
`/opt/odoo19/inventory-migration/bconnect.settings.py`. It contains literal
`MSSQL_DATABASE`, `MSSQL_USER`, `MSSQL_PASSWORD`, `MSSQL_TLS_HOSTNAME`,
`PRICE_UNIT_FIELD`, `EXPIRY_DATE`, and the existing `TAX_NAMES_BY_*` settings.
Do not put credentials into `servers.csv`, a Git commit, or diagnostic output.
The BConnect login must have no write permissions to the source tables.

SQL Server certificate verification is on by default. Use a trusted
certificate. For an explicitly approved legacy SQL Server on a trusted
network only, the private settings can set `TRUST_BCONNECT_CERTIFICATE = True`.
That keeps encryption but does not authenticate SQL Server. It does not change
SSH verification.

## Stock (`item_class_store`)

This is the existing opening-stock cutover, with no manual destination or run-ID
selection. The launcher asks the operator to type `PAUSED` after stopping stock
writers on Central and all enabled Branches. It will not silently assert that
writers are stopped or overwrite live balances. The automatic resume ID is
stable for the same enabled server identities. Immutable source files and older
handoffs remain under `/opt/odoo19/inventory-migration/<run-id>/`.

All store, product, stock, tax, UoM, and synchronization preflights still apply.
Matching openings imported by the old worker on both sides are left untouched.
Before staging new openings, the script checks that their BConnect stock still
matches the saved snapshot. It stages one `bconnect-opening/<E+ store>` document
per store on Central, moving it from `pending_main` to `pending_store` before
commit. It does not write stock on Branch. Receive the same document through
**Pending Stock** on Branch to save stock on both sides. A matching staged or
received opening is skipped on retry.
Investigate any conflicting snapshot or incomplete legacy import rather than
creating a replacement. The low-level coordinator without `--apply` provides a
preflight without staging stock.

## Pending transfers (`Store_Trans_h`)

The script reads BConnect's `stnh_flag = 's'` transfers to activated stores
with transfers enabled and assigned to the enabled Branches. It joins lines
on the transfer ID and both store IDs, and rechecks the sent transfer snapshot
immediately before staging.
Run it at the BConnect cutover so staff do not receive the same goods in both
systems. BConnect is never changed by this tool.

Quantities remain positive physical pieces, including up to six decimal
places. The script first uses the sending `item_class_store` batch identified
by `Store_Trans.st_c_id`, the sending store and the item. If the batch no longer
exists, a largest-unit (`st_itm_unit = 1`) line can supply its recorded cost,
selling price and tax amount. Otherwise a unique destination quote, or a unique
sending-store quote if the destination has none, is required. The existing tax
mapping and below-cost price check still apply. Review reported Exempt
fallbacks before applying. The pending-transfer seed still uses no expiry.
Missing or ambiguous metadata blocks the transfer batch rather than silently
omitting lines.

The Central Odoo shell uses parameterized PostgreSQL inserts in one transaction.
It creates one `ab_inventory_header` per destination/legacy transfer ID, and
links new `ab_product_source`, tax relationships and positive `ab_inventory`
lines in `pending_store`. It checks the deployed receipt engine before the
commit. **It does not create a transfer document, debit the sender, or insert a
pending copy or sellable stock on Branch.** A receiver confirms the stock from
Branch Pending Stock. Central references use
`bconnect-pending/<destination E+ store>/<stnh_id>`.

Matching imports are skipped on reruns, including when the destination already
received them. A conflicting or incomplete reference stops the transaction;
do not delete an existing movement or change its reference to force a retry.
The private `pending-transfer-*.json` report records the Central inventory
header IDs, including the ones already present. No addon upgrade or service
restart is needed to use either migration mode.

## Import Bills (Odoo)

Install `ab_sales_historical_return` on Central, then choose **Import Bills
(Odoo)** or use the direct command from `/opt/odoo19`:

```sh
bash custom-addons/z_tools/migrate_inventory.sh custom-addons/z_tools/servers.csv \
  --migrate-odoo-sales --from 2026-12-01 --to 2026-12-18 --dry-run
```

The range is inclusive in `Africa/Cairo`. Remove `--dry-run` to import after
reviewing the results. The script reads enabled Branches in CSV order without
a BConnect login and asks before continuing to the next server.

Imported bills are historical sale references only. Verified bills are
reported separately from bills imported for review. Review invoices retain
the available source data and warnings in **Import Warnings** on the Central
invoice. They are not marked Paid and cannot be returned or refunded.
Repeating the import does not replace an existing invoice or resolve its
warnings. The import writes no stock movements, payments, refunds, or prior
returns. See the Historical Sales Return addon README for setup.
