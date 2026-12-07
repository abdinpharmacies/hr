# Branch Sales Receiver (Central)

`ab_sales` on `dev-migrate19` receives branch invoices and returns. Install it
on Central when needed. The Sales → Configuration menu opens Customers, Product
Cards, Products, Stores, Replica Databases, and Promotion Programs using their
existing views and access rights.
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
