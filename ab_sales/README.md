# Branch Sales Receiver (Central)

`ab_sales` on `dev-migrate19` receives branch invoices and returns. Install it
on Central when needed. The Sales → Configuration menu opens Customers, Product
Cards, Products, Stores, Replica Databases, Promotion Programs, and Doctors.
Settings administrators can also open Employee Access and POS Roles using
their existing views and access rights. POS Roles also stores the Branch
return, transfer, purchase receipt, and shortage reconciliation permissions.

Doctors is a read-only master list at rollout. Do not add Central doctors
until the existing Branch records have been reconciled and migrated with
their IDs. Branch doctor replication matches on the numeric ID; starting
to create records on an empty Central table could overwrite Branch records.
Prescription products remain on Branch.
Installing Central Sync alone provides inventory access, not sales receipt.

1. Configure the replica, allowed sales stores, and API user in Central Sync.
2. Install **Branch Sales Receiver**. Receipt is off by default for every replica.
3. When ready, enable **Receive branch sales** on the chosen replica. Its v4
   `connection` response now advertises `sales_receipt`. Disabling the switch
   rejects new submissions and retries; it does not delete existing invoices.
4. Review **Sales → Branch Invoices / Branch Returns**. Branch Sales
   Readers see only their assigned inventory stores.
   Sales Managers see all stores.

Use Central Sync's existing `sales_receipt` wire format. Each sale or return
retains its branch document number, transaction time, reported amount, and
original product codes, quantities and units. Sale lines retain their reported
prices. Returns reference the original invoice and branch sale lines. Payment,
cancellation and refund events update only the received document's status.
The journal retains the original event, including its branch totals and stock
evidence. Central does not post a payment, refund, sale or inventory movement.

The journal and sales tables are written together. A retry of the same event
returns the same journal reference. A different payload for that token, a
duplicate business event, or an unauthorized store is rejected. Reports
accepted by an older journal-only Central version are not imported at install:
if needed, replay the original events in order after enabling receipt.

This module targets a clean installation. It does not migrate a database that
already contains the old Reporting Mirror or transactional POS module.

## Replica identity and disk enrollment

The replica serial selects the Central replica record. Central checks the
configured Sales API user, Sales stock roles, and the companies available to
that user. **Allowed Sales Stores** on the replica is the only store list
for Branch API requests, including the stock totals endpoint. Central users
access records under the normal Odoo groups, ACLs, and remaining record rules.

A Sales API user and a Sales Branch Identity can be shared across replicas.
Each replica still needs its own serial and configuration. If replicas share
both credentials and the reported identity, they form one trusted group,
not independently authenticated servers.

Keep existing UUID bindings for Branches using the legacy connection. For a
Branch using disk identity, confirm the intended store and key owner. On its
replica record, enable **Receive branch sales**, leave **Sales Branch Identity**
empty, and assign the permitted stores in **Allowed Sales Stores**. The
first stock-status check with a valid `hdd:` identity from a
Sales Stock API Poster for that store binds the identity. No separate
enrollment switch is needed. Central never clears or replaces an existing
binding automatically. Reconcile open Sales, Transfer, and Cashier
operations before reviewing a replacement disk or switching identity modes.

## Branch record identity and extra fields

On received invoices and invoice lines, `(db_serial, res_id)` identifies the
original Branch record within each model. `id` remains the Central record ID.
The authenticated replica provides `db_serial`; the existing wire keys
`document` and `line` carry the Branch record IDs. Returns keep their existing
source fields and retry keys.

Each invoice includes its lines in the same event. Central creates them in
the same transaction and sets `header_id` to the Central invoice. Unknown
header and line keys (including keys inside a `json_metadata` object) are
retained without applying them. Keep already queued event payloads unchanged.

In **Branch Invoices**, an administrator can select records and use **Remap
Sales Metadata**. It looks for compatible stored fields with the same technical
name, including on the selected invoices' lines. It leaves conflicts, core
workflow fields and incompatible values in metadata. A new many2one field can
use `{"xml_id": "module.record"}` if Central can resolve the reference in the
record's scope. Raw Branch IDs and x2many values are not remapped.
