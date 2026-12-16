# Central-first E+ inventory cutover

Run on `vps-demo-erp19` (hostname `demo-erp`) from `/opt/odoo19/custom-addons`.
The tool targets Central database `erp19`. It sends the SQL worker via SSH to
Branch and runs it under `sudo -n -u odoo19`; there is no addon upgrade, service
restart, or file installation on Branch. This is an offline stock seed, not a
normal Opening Balance document or an ongoing synchronization job.

## Branch registry and source

Use the existing `z_tools/servers.csv`:

```csv
enabled,bconnect_branch_ip,ssh_alias,branch_odoo_db
0,192.0.2.10,proxmox-2,abdin_replica19
```

Use the Branch's BConnect IP separately from its Odoo SSH alias. Only enable
verified destinations. Central must already trust the SSH host keys and reach
the Branch with noninteractive SSH and the existing `sudo` access. The local
Branch replica serial and allowed sales stores must match Central. No password
belongs in `servers.csv` or any artifact. The importer reads the source login,
password and tax mapping from literal settings in `migrate_inventory.sh`; it
never runs that legacy Branch script or changes its contents. The legacy script
contains credentials on Central: do not publish it with credentials in Git.

SQL Server uses encryption and verifies the certificate by default. For an
approved BConnect server without a verifiable certificate, explicitly pass
`--trust-bconnect-certificate` on a trusted route. That preserves encryption but
**does not authenticate the SQL Server**. SSH host verification stays enabled.

## Extract and check before applying

```bash
/opt/odoo19/venv19/bin/python -B z_tools/migrate_inventory_central.py \
  --run-id pilot-20261216 --branch proxmox-2 --extract-only --trust-bconnect-certificate

/opt/odoo19/venv19/bin/python -B z_tools/migrate_inventory_central.py \
  --run-id pilot-20261216 --branch proxmox-2
```

The first command saves an immutable source CSV and identity/checksum manifest
under `/opt/odoo19/inventory-migration/<run-id>/` (private to the operator). It
exports positive inventory from **all** active E+ stores. The second reuses that
CSV without connecting to BConnect, verifies the two databases, and cannot write
stock. An incomplete or mismatching snapshot stops the run without replacing
it. Do not edit these artifacts or put them in Git. Use a new run ID for a new
source snapshot only after verifying that no stock was committed for the prior
snapshot. Existing data is never cleared by this tool.

The Central and pilot Branch `ab_inventory.qty` fields support six decimal
places. Quantities are physical pieces: `0.5` remains half a piece. A tax with
no configured mapping uses the active **Exempt (0%)** definition on both
systems; explicit mappings take precedence. Skip a source row on both systems
if either side lacks an active product match. A conflicting replicated ID or
ambiguous active product still blocks the store. The private selection CSV
records skipped rows and tax fallbacks with their original E+ values.

For the Dec 16 pilot (`proxmox-2`, store 54), the immutable source CSV contained
5,655 rows. The new preflight selected 5,644 rows, including 734 fractional
quantities and 1,553 Exempt fallbacks, and reported 11 skipped rows. Central
and the pilot Branch now have all nine balance and period report fields in
six-decimal format; read-only checks verified that the fields preserve `0.5`.
The importer raises a selling price below the mapped tax-inclusive cost to
that cost plus `0.01`. It leaves prices at or above cost unchanged. The private
`*.price-adjustments.csv` records the original price, mapped cost, and adjusted
price. Central saves the adjusted price in the handoff for Branch; neither the
original E+ snapshot nor its purchase price is changed. Pilot row 991 was the
only adjustment. The pilot passed read-only preflight on both databases; no
stock was written. The importer still blocks fractional writes on sites whose
reports would truncate them.

## Apply, verify, and resume

Keep stock writers paused for the selected stores on **both** systems, and make
sure the snapshot is the intended opening balance. After preflight passes, an
operator can apply explicitly:

```bash
/opt/odoo19/venv19/bin/python -B z_tools/migrate_inventory_central.py \
  --run-id pilot-20261216 --branch proxmox-2 --store 54 --apply --stores-closed
```

The tool validates product/store IDs and unit/tax equivalence. It writes a
saved movement, source, and tax links in one transaction per store on Central.
It then saves a committed handoff CSV and sends the mapped rows to Branch.
Branch saves its own batch and movement; its source `res_id` points to the
Central batch, while the movement points to its local source and is not queued
back to Central. The tool does not create purchasing or accounting documents.

Check saved balances per batch, conversion to pieces, and POS availability
before reopening each store. Recheck the same run while the stores are still
closed to verify that it inserts nothing twice. If Central committed and
Branch did not, use exactly the same run ID and selection again; deterministic
movement references recover the committed Central IDs. If any saved row differs
from the input, stop for investigation rather than supplying a new run ID.
Confirm a full pilot before processing additional branches in small waves.
