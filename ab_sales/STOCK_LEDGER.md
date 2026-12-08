# Branch sales stock ledger

This is the only live Sales and Cashier workflow on `branch19`. Authorized,
enrolled stores use the Sales stock ledger without store switches. Product
search uses saved Branch stock. The all-store balances button still requires
a live Central response.

Branch `ab_sales` needs the canonical `ab_inventory` addon on its addons path.
The Branch technical module `ab_sales_inventory` must not be installed. The
stock cache model of that name still belongs to `ab_sales`.

1. On Central, set up the Branch replica, allowed stores, and the owner of a
   standard JSON-2 key. On Branch, configure the HTTPS URL,
   Central database and key. Assign the Branch operator to the store and to
   **Sales Stock Operator**. Central must grant the scoped credential
   **Sales Stock API Poster** before the first live sale.
   To keep the stock credential separate from master-data replication, set
   the encrypted `ab_sales.central_stock_api_key` parameter. The shared
   connection still supplies the Central URL, database, and Branch identity.
2. Map each Branch source to the Central batch reference and its frozen
   **Sales Reference Quantity per Piece**. Reconcile a signed, saved opening
   balance by store and batch. Do not copy Central database IDs into Branch
   relational fields or recreate old sales as stock movements.
3. Verify the reconciled opening stock and mapping online before selling.
   An empty ledger has no sellable stock. Offline mode assumes the Branch
   controls the stock it can allocate; do not let another workflow issue
   the same stock independently.

POS commits the local stock movement and its event identity, then sends the
sale to Central in the same submission. During a Central outage, Branch can
use its verified local batches and collect payment. The existing stock cron
replays the same sale and payment in order
when connectivity returns. A denial is not an outage. If the terminal cannot
reach Branch Odoo, it can keep a draft but cannot post a stock movement.
`Received` means Central confirmed the posting. Purchase receipt
approval is queued; received pieces are not available locally until Central
confirms the existing pending receipt and its source is mapped. A failed
mapping is left in **Needs Attention**, not silently restocked.

Install the updated `ab_sales_cashier` to collect and refund stock-ledger
documents. A cashier can open a bill without a wallet, but cannot save the
payment until an eligible cash or wallet account is active. A successful
payment records the journal entry and updates the document in one
transaction, with no additional stock movement. Transfer receiving
still depends on a separate transfer workflow. Historical return eligibility
and inventory backfill are not enabled by this addon upgrade.

### Bills with a stock shortage

POS can submit stock shortages with a reason. With no sellable batches it
uses the product's catalog price. It reserves any verified pieces at the
billed price and makes no movement for the missing pieces. Cashier can
collect into an active wallet before reconciliation. Branch keeps the bill
and payment; they are not sent to Central until all stock can be verified.

After recording the real stock and batch mapping, open **Sales → Bills**,
filter by **Awaiting Stock Reconciliation**, and select **Reconcile Stock**.
An administrator, or a user with **Confirm Stock Shortages** and **Sales
Stock Operator** access for the store, can do this while Central is online.
The button allocates the missing stock at the original billed price and
queues the original bill and, if paid, its payment in order. If the newly
available stock is priced differently, the bill stays unresolved rather than
changing the customer's recorded price. Administrators can cancel an unpaid
shortage bill and release its reservations. Returns on a paid shortage bill
require stock reconciliation first.

Upgrade `ab_sales`, `ab_sales_cashier`, and, where installed,
`ab_sales_models_replication` and `ab_branch_api` together to retire old jobs
and stop external API posting. Do not upgrade a selling branch until opening
stock, batch mappings, cashier wallets and Central posting access are ready.
The upgrade does not delete old invoices or replay historical documents. Saved
invoices and their lines remain available; historical pending documents stay
out of the POS Bills workflow, cashier queue, and stock delivery queue.

## Physical disk identity

Sales, Cashier, and Transfers use the Branch disk identity without a
configuration switch. Leave the existing Odoo database UUID unchanged.
Before restarting a Branch that uses a UUID-based binding, reconcile
queued Sales, Transfers, and Cashier handovers and arrange the Central
binding. A queued request keeps its original destination; it is not
rewritten for the disk identity. Check that every Odoo process handling
the same Branch database uses the intended replica serial.

The first Sales use in a fresh Odoo process discovers the first internal disk
with `lsblk`, like the sync uploader. A write-capable transaction refreshes
`server_hdd_serial` for display; requests never trust the saved value from a
database backup. If discovery fails, the disk-authenticated connection fails
instead of falling back to a copied serial or UUID. Do not start stock
posting on a machine whose disk ordering or selected serial is not stable.

Open POS to check stock status for the enrolled store. Central must allow
one-time disk enrollment on an empty replica binding. If a disk is replaced,
reconcile pending documents before requesting an administrator-approved
rebind. Do not reuse another branch's configuration to bypass that process.
