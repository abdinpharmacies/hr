# Branch sales stock ledger

This is the only live Sales and Cashier workflow on `branch19`. Authorized,
enrolled stores use the Sales stock ledger without store switches. Product
search uses saved Branch stock. The all-store balances button still requires
a live Central response.

Branch `ab_sales` needs the canonical `ab_inventory` addon on its addons path.
The Branch technical module `ab_sales_inventory` must not be installed. The
stock cache model of that name still belongs to `ab_sales`.

1. On Central, set up the Branch replica, allowed stores, and the owner of a
   standard JSON-2 key. On Branch, configure `ab_sales.central_url` (HTTPS),
   `ab_sales.central_db`, and the encrypted `ab_sales.central_api_key` for
   Sales, Cashier and operational inventory. Central must grant the scoped
   credential **Sales Stock API Poster** before the first live sale.
   The replication connector has its own `ab_odoo_replication.central_*`
   settings. Both may use the same API key if the Central user is authorized
   for both flows.

   On an existing Branch, copy the current destinations and encrypted keys
   into the new parameters before upgrading. Keep the effective URL, database
   and Branch identity unchanged so queued reports remain valid. Remove the
   obsolete settings only after both connections pass verification.
2. For existing physical stock, reconcile a signed, saved opening balance
   by store and batch. For new receipts, Branch imports the source definition
   when receiving from Central. The **Central Sales Batch** field (`res_id`)
   records the remote ID on the source; inventory movements still link to the
   local source. Do not copy Central IDs into Branch relational fields or
   recreate old sales as stock movements.
3. Verify the reconciled opening stock and mapping online before selling.
   An empty ledger has no sellable stock. Offline mode assumes the Branch
   controls the stock it can allocate; do not let another workflow issue
   the same stock independently.

Before activating Branch-owned stock, POS commits the local movement and its event identity, then sends the
sale to Central in the same submission. During a Central outage, Branch can
use its verified local batches and collect payment. The existing stock cron
replays the same sale and payment in order
when connectivity returns. A denial is not an outage. If the terminal cannot
reach Branch Odoo, it can keep a draft but cannot post a stock movement.
`Received` means Central confirmed the posting. Purchase receipt
approval is queued; received pieces are not available locally until Central
confirms the original receipt. A missing batch definition is imported before
queueing; a missing product, unit, or tax definition or a conflict on a used
batch must be corrected before receipt. The metadata import itself adds no
sellable stock.

Install the updated `ab_sales_cashier` to collect and refund stock-ledger
documents. A cashier can open a bill without a wallet, but cannot save the
payment until an eligible cash or wallet account is active. A successful
payment records the journal entry and updates the document in one
transaction, with no additional stock movement. Transfer receiving
still depends on a separate transfer workflow. Historical return eligibility
and inventory backfill are not enabled by this addon upgrade.

### POS employee selection

The salesperson and delivery selectors list working HR employees. Salespeople
also need a cost center with an external reference. POS keeps the salesperson
already selected on a draft, or defaults to the employee who signed in by PIN.
Draft access still requires the employee's verified POS session.

### POS prices and stock deduction

Priced products list each sellable batch price. The catalog price appears
at zero stock only when it is strictly above every stocked price (or when
no sellable batches exist). Selecting it charges the catalog price and
deducts from the highest stocked price group. Priced lines never spill into a lower price group. Unpriced products combine
all eligible batches into one **All batches** option, using the greater of the
catalog price and the highest stocked price. Compatible batch selling units
are converted to the product default sales unit before quantities and prices
are combined. Batches with incompatible unit categories retain their separate
options. Expired batches and stock outside the selected store are excluded.

A pooled unpriced line can consume different stock prices and expiry dates;
its original batch IDs, physical quantities and revisions remain available for
stock reconciliation and returns. Existing reservations are not deducted
again, and later shortage reconciliation preserves the original billed price.
An insufficient combined balance still uses the existing shortage workflow.

Promotions convert the price per selected sales unit to the promotion's unit
when they differ. The POS preview does not reserve stock or replace the
shortage checks at submission.

### Bills with a stock shortage

POS can submit stock shortages with a reason. With no sellable batches it
uses the product's catalog price. It reserves any verified pieces from the
selected stock price group and makes no movement for the missing pieces. Cashier can
collect into an active wallet before reconciliation. The sale and payment can
reach Central before all stock is available; saved movements are delivered
separately. A submitted bill cannot be cancelled. Use the authorized return
workflow after cashier settlement.

With verified saved stock, use **POS → Sold Without Stock → Reconcile bill**
after signing in with an employee PIN and the reconciliation permission. Branch
appends a new negative saved movement only for the missing pieces. Later
reconciliation does not change what was paid. Bills with erased reservations
must be reviewed; do not reconstruct them by replaying the frozen bill.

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

## Sales, inventory, and cashier delivery

A submitted invoice or return and all its lines are sent as a document.
Central does not create stock from those lines. Jobs build the payload from
committed business records, including the original posted amounts, times,
and line conversions. No delivery JSON or duplicate synced flag is needed.

Branch records verified saved movements separately. Each movement is sent
with the configured `db_serial`, its original Branch `ab_inventory.id` as
`res_id`, and its signed small-unit quantity. The local `res_id` still points
to its business line. Central acknowledges the same origin only once. Sales
and returns use the new path; existing purchases and transfers are not sent
through the new inventory worker.

Sales, returns, eligible saved inventory rows, and posted cashier records
use `queued`, `received`, or `attention` for delivery. A draft or pre-cutover
row without verified posting data is not a queue entry. POS lists shortages
from `without_stock_json` independently. Returning an unfulfilled quantity
reduces the shortage but does not create a stock receipt.

Deploy Central Sales and Cashier support first. Before updating Branch,
archive and verify the legacy delivery columns (sales and return `sync_json`,
cashier journal/close delivery flags and outbound payload). Preserve
cashier journal and close records themselves. Do not backfill old records
by assigning a queued state or use old receipts to reconstruct movements
that were removed. Odoo module upgrades need not physically drop obsolete
columns; leave those database columns intact until the archive is verified
and any physical cleanup is performed as an explicit maintenance step.

Keep **Deliver branch sales reports** active at one hour. A system
administrator can use **Sync Pending Records** on the current Branch Replica
form. It sends due records and retries records needing attention without
reposting Branch stock or payment. See [Sales Queue](../ab_sales_queue/README.md).

**Store Balances** always shows the current Branch store from local
`ab_inventory`. Other authorized stores read the Central mirror; if Central
is unreachable, the display may use a snapshot from `ab_sales_inventory` up
to 24 hours old. Cached rows show their timestamp and cannot be used for
stock posting. A denied request never returns cached rows.
