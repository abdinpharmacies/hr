# BConnect inventory migration

Run on `vps-erp19` (hostname `demo-erp`) from the SSH checkout
`/opt/odoo19/addons-erp19`. Central Odoo database: `erp19`.

```bash
cd /opt/odoo19/addons-erp19/z_tools
bash migrate_inventory.sh selected-branches.csv
bash migrate_inventory.sh selected-branches.csv --migrate-stock
bash migrate_inventory.sh selected-branches.csv --migrate-transfer
```

With no option, choose a mode from the menu. Opening stock, pending transfers,
and cashier opening visit every enabled row in the supplied CSV. Cashier
opening uses at most one destination store per Branch.

## Configuration

The existing CSV columns are `enabled,bconnect_branch_ip,ssh_alias,branch_odoo_db`.
Use the SQL Server IP separately from the Odoo SSH alias. Only enable verified
Branch entries. For a first check, use a separate CSV (for example,
`selected-branches.csv`) with the same header and just one verified test Branch
enabled; do not use the full `serv-prod.csv`. Central's Allowed Sales Stores
determine destinations. The Branch must report the same store mapping, and the
Central standalone receipt workflow must be installed. The script uses
noninteractive SSH with host-key verification and the existing Odoo OS user;
no files are installed on Branch. For an unknown host, enroll its independently
verified host key in the operator's `known_hosts`, or configure a trusted SSH
host CA so valid Branch host certificates are accepted automatically. Investigate
any unexpected key change; do not disable SSH host verification.

Central uses `/opt/odoo19/conf-erp19.conf`. On a different Central installation
set `MIGRATE_INVENTORY_CENTRAL_CONFIG` to the absolute path of its active Odoo
config, readable by the `odoo19` OS user. Branches still use their own
`/opt/odoo19/odoo19.conf`; the Central override is never sent to a Branch.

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
For opening stock, a blank, nonnumeric, nonfinite, or negative source selling
price or purchase price is replaced with zero in the import. The selection
audit records each original value and replacement. The BConnect source and
saved snapshot are unchanged, and the existing below-cost adjustment still
applies.
Matching openings imported by the old worker on both sides are left untouched.
Before staging new openings, the script checks that their BConnect stock still
matches the saved snapshot. It stages one `bconnect-opening/<E+ store>` document
per store on Central, moving it from `pending_main` to `pending_store` before
commit. It does not write stock on Branch. Receive the same document through
**Pending Stock** on Branch to save stock on both sides. A matching staged or
received opening is skipped on retry.

Each Branch is checked and staged independently. If a Branch fails, the
launcher reports it and continues with the other Branches. Branches that claim
the same destination are all skipped. Each Branch's new openings commit together
on Central, and a later failure does not undo earlier commits. A run with any
skipped or unconfirmed Branch exits nonzero after the summary.

If staging was not confirmed, check the original receipt references before
retrying. Use the same enabled server list and resume ID to reuse the saved
snapshots and skip openings already staged or received.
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
exists or has no usable quote, the script tries the largest-unit
(`st_itm_unit = 1`) transfer line, the destination store, the sending store,
then BConnect's item-catalog default selling price, cost, and tax. Within the
first usable source, it selects the highest selling price and uses the highest
cost to break a tie. Missing, invalid, or conflicting tax on the selected
quote uses Exempt (0%); otherwise the normal tax mapping applies. The
below-cost price check still applies. The audit records price resolutions for
new transfers. The pending-transfer seed still uses no expiry. Missing prices
with no usable default or conflicting item codes still block the Branch rather
than silently omitting lines.

The Central Odoo shell uses one transaction per destination Branch. Failed
Branches are reported and skipped; later failures do not undo successful
commits. If multiple Branches claim the same store, all those Branches are
skipped. The script exits nonzero after the summary if any Branch needs review.

Staging uses parameterized PostgreSQL inserts. It creates one
`ab_inventory_header` per legacy transfer ID and exact sender/destination pair,
and links new `ab_product_source`, tax relationships and positive `ab_inventory`
lines in `pending_store`. It checks the deployed receipt engine before the
commit. **It does not create a transfer document, debit the sender, or insert a
pending copy or sellable stock on Branch.** A receiver confirms the stock from
Branch Pending Stock. New Central references use
`bconnect-pending/<destination E+ store>/<stnh_id>/<sender E+ store>`.
Older references without a sender suffix are matched by their recorded
sender and destination, not renamed.

Matching imports are skipped on reruns, including when the destination already
received them. A conflicting or incomplete reference stops that Branch's
transaction; do not delete an existing movement or change its reference to
force a retry. If staging is unconfirmed, check the original receipt references
before retrying. Private `pending-transfer-*.json` reports record the Central
inventory header IDs per Branch, including the ones already present. No addon
upgrade or service restart is needed to use either migration mode.

## Import Bills (Odoo)

Install `ab_sales_historical_return` on Central, then choose **Import Bills
(Odoo)** or use the direct command from `/opt/odoo19/addons-erp19/z_tools`:

```sh
bash migrate_inventory.sh selected-branches.csv --migrate-odoo-sales \
  --from 2026-12-01 --to 2026-12-18 --dry-run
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

## Import Cash & Treasury Opening Balances (BConnect)

Option **4** on Central posts automatically. To preview without posting, run
this command from `z_tools`:

```sh
bash migrate_inventory.sh selected-branches.csv --migrate-cashier-opening --dry-run
```

The tool reads `F_Cash_Store` with the existing read-only BConnect login. It
expects exactly one active type `1` row (account code `cash`) and one active
type `2` row (account code `treasury`). Missing or duplicate active rows stop
the import for that Branch; the script warns and moves on. Balances must
already be in the Branch journal's unit of account. Sub-cent amounts round
to the nearest cent, with half-cent ties rounded away from zero. The preview
and private snapshot retain both the original and rounded amounts when they
differ. No currency conversion is performed.

For each enabled Branch, the script automatically selects its only active
Allowed Sales Store if there is just one. If there are several, choose one or
press Enter to skip that Branch. If a BConnect connection/query or Branch SSH
connection fails, choose retry, skip (default), or quit. Both Odoo cashier
accounts must be active and available for that store, with matching codes and
account types. Verify the two displayed amounts against the BConnect close.
Option 4 adds those amounts to the existing Branch journal, even if the store
has posted entries. Review the current, added, and resulting balances: do
not import amounts already included in the Branch journal.

Freeze BConnect cash activity and pause Branch cashier posting before running
the live import. Without `--dry-run`, the script posts after store selection
and validation, without a separate confirmation prompt. It rechecks the
BConnect snapshot and Branch journal before
adding one opening header with two lines through the Branch Odoo shell. It
keeps the current shift and uses normal Branch journal synchronization. It does
not edit older entries, move cash between accounts, write to BConnect, or post
a general-ledger opening. The final summary distinguishes posted, existing,
previewed, skipped, and unprocessed Branches and any that need verification.
Skipped or unverified work makes the command exit nonzero.

The private `cashier-opening-*.json` file binds a BConnect source to its
destination store and amounts before posting. If the result is uncertain, select
the same store with the same snapshot; the tool reports a matching opening
without posting again. Investigate conflicts before retrying. Do not delete
the private file or the journal entry to force a different import.
