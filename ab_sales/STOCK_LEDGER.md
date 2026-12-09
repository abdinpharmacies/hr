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
deducts from the highest stocked price group. Unpriced products list only
the greater of the catalog price and the highest stocked price, deducting
from that same highest stocked group. A line never spills into a lower
price group; an insufficient quantity uses the shortage workflow.

Promotions convert the price per selected sales unit to the promotion's unit
when they differ. The POS preview does not reserve stock or replace the
shortage checks at submission.

### Bills with a stock shortage

POS can submit stock shortages with a reason. With no sellable batches it
uses the product's catalog price. It reserves any verified pieces from the
selected stock price group and makes no movement for the missing pieces. Cashier can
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

## Branch-owned stock pilot

An activated store sells and receives sales returns against its Branch
ledger alone: saved movements minus local reservations. A sale, return,
payment, or refund commits with its delivery event. The existing Sales cron
replays events in store sequence. A timeout or a rejected event does not let
later events pass it. Purchase receipts and transfers still require Central;
the transfer dispatch reconciliation guard remains in effect.

Before cutover, pause stock activity for the store, reconcile actual stock
and every batch on both instances, and clear queued receipts, transfers, and
Sales operations. On Central, an administrator grants the store to its intended
replica using `ab_sales_sync_request._grant_local_stock_owner(store, replica)`
in an Odoo shell. On that Branch, run `store.action_activate_local_sales_stock()`.
Activation refuses different per-batch balances. It does not import, overwrite,
or create stock. Do not resume issuing stock on the old owner or activate a
restored Branch database as a replacement without reconciling the outbox.

Use `store.action_retry_local_stock_sync()` only after diagnosing and fixing an
event that needs attention. It retries the same event identity, not a new sale.

**Store Balances** always shows the current Branch store from local
`ab_inventory`. Other authorized stores read the Central mirror; if Central
is unreachable, the display may use a snapshot from `ab_sales_inventory` up
to 24 hours old. Cached rows show their timestamp and cannot be used for
stock posting. A denied request never returns cached rows.
