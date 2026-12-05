## Inventory-only central installations

The POS Store Balances dialog uses `store_totals` for one product across all
active sale-enabled stores. Quantities only are shared; detail and checkout
remain scoped to the selling replica. Branch catalog browsing uses local stock.

Install `ab_central_sync` for replica enrollment and the v4 model API. Its only
direct addon dependency is `ab_inventory`; `ab_store` supplies the replica.
Assign sale-enabled stores on the replica before pairing. The writer's explicit
Inventory Stores, when set, further narrow access for operations other than
`sales_stock`. For a branch POS stock lookup, only the matched active replica’s
sale-enabled Allowed Sales Stores determine detail access for an authenticated
Central Inventory Writer; no personal or purchase-user assignment is required. Additional stores for totals
are separate and never grant batch or transaction access. The default policies expose products and branch-scoped inventory
for reading. The v3 connection probe reports protocol 0 (no native ledger).

V4 advertises `sales_stock` without Central Sales. It advertises `sales_receipt`
only when the optional `ab_sales` receiver is installed and **Receive branch
sales** is enabled for the authenticated replica. Branches
may send their pre-pairing backlog; receiving an invoice, payment, cancellation,
return or refund stores the read-only document and its journal acknowledgment
without posting stock or cash. See [the API contract](API_SETUP.md#offline-sales).

V3 POS replay, native snapshots and opening balances require `ab_central_sync_native`.
Online POS receipt approval and shortage confirmation also work on the core installation:
see [Online stock confirmations](API_SETUP.md#online-stock-confirmations).
The passive Sales mirror is not that stack. `ab_central_sync_replication`
installs automatically when both Central Sync and Odoo Replication are present.

## Approved local Central unit repair — 2026-12-03

The local restoreDb unit cutover is complete. Original unit identifiers and
conversion mappings are retained in m19_uom_evidence. Post-upgrade checks found
no changes to the captured inventory quantities, prices, purchasing links or
accounting inputs. Central is running again, and original Model API request 33
completed once without a per-request JSON file. Doctor replication remains off.
See API_SETUP.md for the targeted upgrade list, checks and private backup path.

## Current queue storage — database only

Model API requests are retained in ab_branch_gateway_request, like the durable
Inventory Sync database queue. Per-request JSON files and the export action
have been removed. Retry/status/replication behavior is unchanged. JSON remains
the HTTP payload and database field format. Historical recovery files are left
untouched. Earlier references below to file exports describe the old behavior.

<<<<<<< Updated upstream
# Inventory synchronization workflow

## Connect a fresh branch and sell

1. Match the active replica on both databases. The branch Odoo configuration's `db_serial` selects the replica. Its serial and **Allowed Sales Stores** must agree with central by store code. Give the central API account **Inventory Writer** and the intended inventory stores.
2. In the branch's **Settings → Technical → System Parameters**, set `ab_central_branch_connection.url`, `ab_central_branch_connection.database` and `ab_central_branch_connection.api_key`. Use the central address, central Odoo database name and the writer's API key.
3. Open the branch POS or submit through the normal branch sales API. The first stock request or checkout connects the store and enables new central purchases for it. The branch downloads the store’s posted stock, including a zero balance for an empty store. Complete this first download online after upgrading a live store.
4. Sign in with a sales employee. Look up an item, submit a sale and collect payment. During a central outage the branch can open new bills, sell, return items from eligible local invoices and issue refunds against its last complete stock download. The central inventory report shows physical units, while the POS shows the selling unit.
5. Submit a new central purchase and receive it from the branch POS. Refresh the item to see the increase. Purchase documents already pending at connection keep their status. Only posted movements contribute to stock.

The branch records a local delivery operation for each new sale and return. After the local transaction commits, it sends the operation to central. If a reply is lost, it checks the same operation before retrying. Payments and refunds are recorded on the branch and queued with their original sale or return. Offline sales reserve the sold batches immediately. Returned stock becomes available to sell after central posts it and the branch refreshes stock. The first connection records the latest local outgoing serial so the branch’s prior journal entries stay historical.

Stores with an already active pilot or verified opening continue using their existing stock protocol. The snapshot and historical rollout procedures below apply to those installations.
=======
## Current separate Model API — 2026-12-03

Model operations now use /ab_central_sync/v4/models/<action>, sharing the existing
connection and security helpers. Masters are queued before Central save and
appear/change locally only through enabled replication. Inventory routes and
business files remain unchanged. Model policy refresh and recovery are separate
from Inventory connection/retry. See Central ab_central_sync/API_SETUP.md for
current operation flows, compatibility, model job configuration and recovery.
Earlier local-first master descriptions below are historical. Accounting drafts
continue posting only on Central; stock and cashier ownership remain unchanged.

# Inventory synchronization workflow — 19.0.7.0.0

The planned unified model API is specified in [Branch and Central API cycle](API_CYCLE.md).
It uses one shared Read Only or Read & Write policy per model. That future
contract does not change the active version 3 inventory workflow below.
>>>>>>> Stashed changes

## Ownership

Install ab_central_sync on central and ab_branch_sync on branches. Bills remain
in the branch for POS and cashier operations. Central owns the inventory ledger
and records the corresponding sale/return. Callcenter still calls ab_branch_api
on the branch. Cashier payments and accounting remain branch operations.
The branch does not install ab_inventory, ab_stock_integration, purchase receipt,
opening-balance or purchase-accounting modules. Staff enter all stock receipts,
opening balances and adjustments in central. Branches refresh posted batches from central and deduct local reservations that the download has yet to include.

The green **Store Balances** button looks up the selected product through the central `store_balances` API. An active cashier session opens the lookup from an assigned till. Central returns the store code, name and available quantity for its allowed stores and any additional sale-enabled stores explicitly selected for totals. The report uses the product’s default selling unit. It shows **Unavailable** when central has no confirmed quantity or the stock unit needs reconciliation.

The green stock badge on a POS line sums the unfiltered report in the product’s default selling unit. A ≥ prefix marks the sum of reporting stores when other quantities are unavailable. A dash means no quantity is available. The gray badge refreshes the bill store’s own stock.

Search by store name or code. Combine the stock status filter with **My POS stores** or **Other stores**. The total covers the visible rows when each has a reported quantity. Refresh reads central again and retains the search and filters. Stock allocation, purchase receipts and transfer actions still require their existing store permissions.

Staff enter sales, returns and payments on the branch. On central, the Sales app provides configuration, reporting and synchronization review. Authenticated branch operations continue to post centrally under their enrolled store and API account.

## Connection and stock

Central authenticates an active **Inventory Writer** using an Odoo API key. The replica's **Allowed Sales Stores** and the writer's Inventory Stores determine which stores can be used. Keep the existing POS employee profiles on both sides.

An ordinary key requires an explicit Inventory Stores assignment overlapping the selected replica or a unique designated API user assignment for purchases or transfers. An unassigned writer cannot discover a replica by company. If the writer serves several replicas, issue a separate key for each in Odoo's **Preferences → Account Security**. Enter `replica:<db_serial>` as the key description, for example `replica:29` for replica serial 29. Use the replica serial even when its store code differs. Issue the key as a central Inventory Writer with Settings access or existing authority for the replica's full sales-store list. The generated key authenticates only that replica's inventory endpoints. Revoking it or removing Inventory Writer access stops synchronization.

The first branch POS or sales API operation uses the saved central connection parameters.

Central posts as the authenticated Inventory Writer. The branch employee remains
bill metadata, and its replicated employee/profile must exist when employee
sessions are installed. A server-only trusted replay context authorizes this
transport without a central employee PIN or POS service-user configuration.
Ordinary branch POS and cashier session checks remain in force.

Checkout refreshes the products on the bill from central before approval. Network
outages and central HTTP 5xx failures permit the last complete snapshot to be
used. Authentication/business errors do not select offline fallback. A first
complete stock snapshot is mandatory. There are no offline quotas or cache-age
selling limits. Existing shortage and business-validation rules remain in force.

Sale approval and its immutable outgoing inventory operation commit together.
An immediate post-commit delivery attempt checks central status before submission;
uncertain outcomes retain the original token. Branch bill inventory status is
separate from cashier status. A locally pending/saved bill is not proof of central
inventory acceptance. The bill form and POS status API expose inventory state,
central bill reference, and diagnostic details. Existing callcenter responses
continue exposing sync_state and sync_message alongside their branch bill reference.

## POS opening and connection status

The branch POS header shows a compact central connection tag. Once a store and,
when installed, an active employee session are available, it synchronizes in the
background: verify central identity/protocol, deliver up to ten queued protocol-3
inventory events for that store, then check its stock snapshot. Existing retry/hourly jobs handle the remaining work. Legacy protocol-2
events are not replayed. POS requests cannot operate outside the current replica,
authorized stores, user access, or employee authorization.

The tag checks the selected store every 10 seconds while the POS is open.
The branch parameter `ab_central_branch_connection.pos_sync_interval_seconds`
sets the interval (1–86400 seconds). A tab waits for its current request to finish.
For a store with a staged native ledger, central compares the branch's last
published snapshot token with current stock and acknowledgments. A match confirms
the cache with an empty product response. A change triggers a full download.
Older servers and other native ledgers continue to serve full snapshots.

Clicking the tag or recovering from a connection failure requests a full refresh.
A partial checkout refresh invalidates the full-store token. The next timer
checks the whole store. Tills refresh visible balances when the snapshot,
local sale reservations, or the business date changes. Closing a tab stops its timer.

## POS pricing and stock allocation

Deploy the central pricing update before the matching branch update. Each new branch sale records its product Priced settings in the authenticated sale payload. Central validates the charged price against its current eligible stock and catalog using the recorded setting. The synchronization journal retains the original payload for acknowledgment and retry.

For a priced product, the cashier can choose a stocked price or the catalog price. Only stock at that price can cover the line. For an unpriced product, the POS charges the higher of the catalog and highest eligible batch price and combines all eligible batches. Both systems deduct by earliest expiry in the selected store and retain each source price and cost separately from the charged price.

Price buttons show quantities in the selected unit after earlier lines on the bill. Submit rechecks stock. A shortfall requires a reason on that line, including details for Other. Later checkouts use the remaining stock after earlier local sales, even while central is offline.

## Immediate stock display after sale approval

A confirmed branch POS response includes absolute sellable balances for its line
products: the last central snapshot minus durable local reservations. This read
never contacts central and works offline. The same feedback is available for
idempotent retries and recovery after a lost response. The stored central snapshot
is not decremented; its acknowledgment watermark/serials prevent double deductions
when central later includes the sale in a new snapshot.

On the first confirmed response, the branch POS updates product cards and open
draft lines for that store immediately, invalidates older balance/search reads,
and refreshes visible stock/filter results from the branch. It replaces absolute
balances rather than subtracting client-side quantities. Repeated confirmations
cannot deduct again, other stores are untouched, and draft quantities/prices and
cashier/payment processing remain unchanged.

## Product units and inventory basis

Product, purchase, audit, and sales units use `ab_product_uom` within the
product's category. The active reference unit has factor 1. Inventory movements,
central snapshots, and branch reservations are measured in that reference unit,
with up to eight decimal places. A purchase receipt or POS sale converts its
selected unit through the canonical factor. Central source prices and costs are
converted from the source's purchase unit to the reference unit before sale
price matching. T500 BOX has factor 1, so one BOX adds or deducts one reference
unit. New central allocations record that reference unit in `uom_id` and
`stock_uom_id`.

The retired `ab_uom` and `ab_uom_type` models are no longer used. The backed-up
experimental T500 ledger and old bill stock evidence were normalized once to
preserve 21 BOX in central stock. Cashier payments and monetary totals were not
changed. A fresh snapshot with `stock_basis=product_uom_reference` is required
before selling from the cache; normal offline fallback then applies.

## Delivery and central posting

New operations use protocol 3 at /ab_central_sync/v3/. Central commits stock,
its bill representation, and the operation result atomically. Duplicate tokens
return the original result. A changed payload is rejected. Central checks the API key, writer role and replica sales-store access on every request.
Central selects actual stock batches; agreed quantities, prices, promotions and
totals must still match. Inventory conflicts remain visible for reconciliation.

Independent bills do not wait for unrelated serials. Return/payment-status/
cancellation events depend on their original accepted bill; returns also depend
on its collected status. Protocol 3 cashier events only update the central bill
status through its existing transition; they do not create central payment or
accounting records. Protocol 1/2 endpoints reject requests with HTTP 426; they cannot post payments.

Delivery retries run every minute. Full stock refresh runs hourly. Successful
stock posting refreshes affected products; connection failures mark the connection
for a complete refresh on recovery. Sync Now delivers queued operations then
refreshes stock. Older installed noupdate retry jobs need their interval reviewed
during the bounded pilot cutover; fresh installs receive the one-minute schedule.

## Snapshot replacement (snapshot installations)

Central reads each stock page from a consistent database snapshot. On a full download the branch checks the stock revision, accepted watermark, sparse accepted serials and, when supplied, the snapshot token on every page. The staged ledger token covers the store’s batch quantities and valuation, product prices and units, taxes, expiry date cutoff and journal acknowledgments. Concurrent full downloads share the replica lock. Checkout can fetch the products on its bill while a full download is in progress.

The branch takes the store lock when publishing the completed cache. A busy store defers an automatic refresh. A partial download or a changed revision rolls back, preserving the previous cache. A complete replacement sets the cached balance of omitted products to zero. Checkout retains its client invoice token when Odoo retries a brief publication lock conflict.

Availability is the latest snapshot less local sale deductions not represented
in that snapshot. A contiguous acknowledgment watermark plus sparse accepted
serials accounts for independently posted bills beyond rejected predecessors.
Acceptance alone does not release a deduction: the installed snapshot must
acknowledge it. If central batch selection changes, pending quantities also reduce
remaining product batches conservatively. Concurrent tills share the same store
lock. Returns/cancellations increase availability only after central stock refresh.

## Manual Retry and existing operations

In **Sales → Configurations → Branch Synchronization** on the branch, open a protocol-3 outgoing operation and click
Retry. It immediately checks central status. Missing or retryable operations are
submitted immediately; rejected operations are retried on central with the same
immutable payload, token and hash after their underlying issue is corrected.
An already accepted operation returns its existing central bill without repeating
stock deduction. The result is shown and the view reloads. An offline attempt
remains uncertain with a visible warning and is eligible for the minute retry job.

Protocol-2 pilot rows remain immutable and require manual reconciliation;
the new Retry button does not convert or replay them. No bills, stock movements,
payments or journal identities are deleted by the connection reset. Old pairing
credentials and connection settings are cleared during this development cutover;
enter the new user key and reconnect before selling. Central must be upgraded
before branch. No production migration hook is shipped.

Update this workflow whenever ownership, transport, snapshots, recovery, or
integration behavior changes. Keep both worktrees' role documentation aligned.

## Central installation with a legacy purchase ledger

On dev-migrate19, upgrade Inventory when installing Central Synchronization so the Sales operator and Inventory Writer can resolve their inventory roles and store assignments. Replica setup and synchronization diagnostics are available under Sales → Configurations. Stores continue to use their configured sales backend. New purchase invoices select an active unit from the same product category as sales. The invoice defaults to the product’s purchase unit, falling back to its sales unit. Central records the selected unit and its physical conversion on the batch. Receivers see the recorded purchase unit. Historical documents retain their original units.

Selecting the POS store authenticates the API user and verifies the replica and store codes on both databases. A branch that supports legacy ledgers reports a successful connection with stock unavailable. It keeps queued transactions and cached stock, suspends delivery, and leaves native sales and purchase receipt approvals unavailable. Older branches require native inventory to enroll.

After conversion, select the store in POS again. The branch checks existing native documents and downloads a complete stock snapshot before enabling native stock operations.

## Native inventory for one enrolled store

Central and branch use `ab_product_uom` for sales, purchases and stock sources. On the migrated central database, each batch stores its source factor, reference units per box, physical units per box and recorded unit label. Returns and stock valuation use that batch's conversion. For example, an old box can contain 30 physical pieces while a new box of the same product contains three current selling units. Both boxes can use the current BOX identifier. For a new catalogue category without a unit named BOX, the largest active unit provides the pack size. The integer quantity of each historical movement retains its original meaning.

For an existing central database with legacy source units, run `tools/migrate19_product_units.py check` against the old schema. Stop central workers, run `apply --write --uuid <database-uuid>`, then upgrade `ab_product,ab_product_source,ab_inventory,ab_purchase,ab_eplus_replication,ab_stock_integration,ab_central_sync`. Each script command takes `--config <odoo-config> --database <database>`. Run `verify` before reopening for business. Verification compares the captured data at the cutover, including signed movements, invoice and return links, prices, selling defaults and store activation. The original unit identifiers, labels, ratios and integrity checks are retained in the private database schema `m19_uom_evidence`. The previous opening-balance and ledger-conversion tools require the pre-cutover schema and their original evidence.

A store can switch to native inventory while the same central database continues to serve legacy stores. The external cutover maps the legacy package to the product’s native reference unit. Every posted movement retains its physical smallest-unit count, store, source and document line. Products with unverified packages cannot be received or sold. For opening batches on hold, the branch has no sellable quantity.

The branch downloads the opening with a revision newer than its existing cache. The enrollment also identifies the last historical outbound serial. Delivery resumes after that serial. Older operations remain available in the journal for review. A full connection refresh obtains quantities, source identities, prices, costs and expiries from central.

<<<<<<< Updated upstream
Submitting the purchase posts supplier accounting and makes the invoice available in the branch POS receipt dialog. An employee with View Purchase Receipts can open the dialog after POS login for that store. Approve Purchase Receipts also permits confirmation. The branch POS requests its pending receipt count at opening and every 10 minutes. Central returns just the count for the tag, and includes the same count with each live receipt page while the dialog is open. Central checks the replica, designated purchase API user, store and reviewed revision. Approval locks the invoice and posts its stock and receiver confirmation in one transaction. Duplicate requests observe its saved state. The credit notice continues to reverse the received batch through the existing purchase and accounting workflow.

## Branch shortage API

The enrolled branch calls the v3 `pending_shortage` endpoint to count or page through accepted sales with open shortage lines. The response identifies the original branch bill and line and expresses each eligible batch balance and price in the sale unit. Queries use the same designated replica API user as live purchase receipts.

`confirm_shortage` takes the reviewed revision, request ID, shortage, batch, quantity, verification note and the branch Odoo login supplied by the branch backend. A successful request writes the stock issue and the audit evidence in one transaction. If the response is lost, `shortage_confirmation` looks up the same ID. A retry with identical content returns the recorded result. A changed review requires the receiver to reload the line.

## Test a sale with a stock shortage

Use the development databases and a product with verified units at native store 29. Use one sale unit throughout the example. Record the product, two batch identities, costs, expiry dates and starting balances. Use a product with exactly two units available at the selected sale price and no other sellable stock at that store.

1. In the branch POS on port 4097, sell five units at that price, select the appropriate shortage reason and settle the bill. Wait for the sale and settlement to show Accepted in Branch Synchronization. Record the branch bill number and the central sale reference from the sale operation.
2. On central, port 4069, open Sales → Reports → Sold Without Stock. Find the bill and product for store 29. Sold should be 5, Deducted 2, Shortage 3 and Outstanding 3. The initial batch should be at zero. At this point the branch can return up to two units, subject to the normal return policy.
3. Submit a purchase for three units of the same product to store 29 and approve it in the branch POS purchase receipts popup. Use a distinguishable, unexpired batch. A different batch price also tests that the original bill keeps its price. Check the central batch balance is 3 and Outstanding is still 3.
4. On the branch POS, sign in to Odoo with Confirm Stock Shortages assigned to store 29. Open Sold Without Stock beside Purchase Receipts and find the original bill and line. Select the batch physically supplied to the customer, record how you identified it, enter one unit and click Confirm stock issue. For a promised delivery, record the issue when the goods are handed over. Expect a batch balance of 2 and Outstanding of 2. An already-open second review must be reopened after the first confirmation. Open a fresh review and confirm the remaining 2. Expect a batch balance of zero. On central, clear the Open filter, open Review shortage on the Resolved row, and verify the issue quantities, receiver, replica and movement references in its history. Compare the original bill price and total with step 1.
5. With central reachable, open the settled original bill in branch Returns and load its lines. Five units should now be returnable, less any previous posted returns. Return five and let the return synchronize. Central should restore two units to the original batch and three to the reviewed batch, each at its original issue cost. Verify the refund against the original bill. Reloading the original should show no further returnable quantity on that line.
6. For negative checks, try confirming more than the batch contains, omitting the verification note, or resolving with a report-only account. Each must leave the balance unchanged. Retrying the same confirmation must leave one movement for that confirmation. During a connection outage the branch uses its last confirmed return limit. Reopen the return online to pick up a newer resolution.

For a rejected incoming sale, use Sales → Configurations → Central Synchronization and read the rejection on that sale. The Rejected branch sales button on the shortage report opens this queue for synchronization managers. Correct the reason for rejection and retry the original operation, or use the existing administrator reconciliation workflow with a matching posted central bill. An accepted incoming sale has a Sold Without Stock button scoped to its own bill and store.

## Branch transfers

Install `ab_central_transfer` on central and `ab_sales_transfer` on each participating branch. Use the existing enrolled central connection. Each participating store needs its own active native ledger, verified product units and an active replica covering that store. Assign the intended peer stores to the transfer writer's Inventory Stores.

Transfers use the same branch API key, Inventory Writer access and store enrollment as native sales. The employee’s POS role controls transfer access within the selected store. Enable **View Transfers** to open the screen and select **Request Transfers**, **Dispatch Transfers** or **Receive Transfers** for the actions the employee can perform. The request permission also allows cancellation, and the dispatch permission allows declining a request. Central records the API user and signed-in employee on each confirmation and checks that the store is the sender or destination for the action.

Open **Transfers** in the branch POS header. In the popup, the destination can request stock and the sender can fulfill the request across shipments. Alternatively, the sender can dispatch directly. Dispatch posts the selected batch out of the sender. The receiver enters the actual count in smallest physical units per batch. Outstanding units remain in transit. Cancellation and decline close the unfilled part of a request. The shipment and confirmation history remain available from either participating store.

The branch calls `POST /ab_central_sync/v3/transfers` online. All document IDs, batch choices, balances and confirmations come from central. Retry an interrupted confirmation using **Retry confirmation**. After reopening the POS popup, refresh the relevant list and inspect the confirmation history before submitting a new operation. The branch stores no transfer records or offline transfer queue.

## Bulk activation from posted central openings (snapshot installations)

Upgrade Central Synchronization on central and Branch Synchronization on each branch. Keep the databases connected to their intended replicas. Freeze sales, receipts, returns, transfers, financial settlements and integrations for the participating stores until validation finishes. The central opening process must save both the opening document and its inventory movements. A draft movement still awaiting store confirmation blocks activation.

1. In **Sales → Configurations → Replica Databases**, select the participating replicas and use **Action → Prepare inventory rollout**. Central prepares one entry for each sales store without an existing native ledger. The action opens the selected replicas’ rollout entries. Review the proposed openings and the API account for each store. The default account comes from the replica’s purchase receipt configuration. It must own the existing branch credential and have Inventory Writer access to the store. Each store must belong to exactly one active replica. Confirm a zero opening explicitly for an empty store.
2. The branch retry scheduler uses its configured URL, database and API key to check in. The **Report** shows the cutoff serial and outstanding operations. Reconcile each pending operation against its sale, return, settlement or receipt. Record one line in **Cutoff reconciliation evidence** per pending operation, using its serial, an equals sign and the disposition or document reference. Document unjournaled historical activity separately. Central preserves this record when activation succeeds. An outstanding purchase that already has a receipt reference remains pending for its normal approval. An older pending purchase without a receipt reference needs reconciliation before activation.
3. Select the prepared entries and choose **Validate openings**. Review issues by store. Central verifies each selected posted line, its corresponding saved movement, batch identity, cost, expiry, recorded conversion and physical quantity. Expired batches cannot enter the sellable opening. Resolve them before activation. Use **Reset check-in** only on an unactivated store after resolving an incorrect branch identity. A new report requires review if the cutoff changed.
4. Choose **Activate branches** while trading remains frozen. Each validated store commits independently. Central annotates its existing movement IDs with native reference quantities and assigns the cutoff journal serial. Sales units come from the product catalog and physical conversion comes from each batch. Repeating the action skips activated stores. Existing pilot ledgers retain their own setup.
5. Leave the branch scheduler running. It replaces the store cache from a full central snapshot, validates selling units, and compares physical quantities for every product and batch. Missing products, inconsistent units and unexpected quantities block readiness. The branch records the verification together with the cache. On the next check-in central compares the branch acknowledgment with the approved opening. Reopen a store only when it shows **Ready**. If delivery is interrupted, the scheduler retries. The store’s old branch cache and the legacy seed scripts are unnecessary as opening evidence.

## Fresh branches with centrally seeded stock (snapshot installations)

Upgrade `ab_central_sync` on central and `ab_branch_sync` on the branch and restart their Odoo workers. The branch needs its replicated store and product catalog and the usual central connection settings. Complete the central seed before connecting the fresh branch. Keep stock posting for the participating stores paused until they reach **Ready**.

The trusted seed job can call `env['ab_inventory_rollout']._finish_fresh_seed(store, balances)` in its central transaction after posting all movements. Pass the seed input's expected positive balances as triples of product code, central source ID and whole physical units. An explicit empty list certifies an empty store. The method compares posted movements to the supplied counts and binds the completion record to the unique active replica assigned to the store. Each saved movement needs its own source document reference within the store and a batch with a recorded unit conversion. A partial seed, a pending movement, or a previously enrolled store blocks new enrollment.

For stock already seeded, supply the same counts in a private JSON manifest outside Git. Use the intended central database name and its actual `database.uuid`. For example:

```json
{
  "database": "central_db",
  "database_uuid": "<central database.uuid>",
  "stores": {
    "29": [["T500", 12345, 15]],
    "30": []
  }
}
```

From the migrate worktree, run the bulk check in a dedicated central Odoo shell. Substitute your executable, config, database and manifest paths.

```sh
INVENTORY_SEED_MANIFEST=/private/openings.json \
  odoo-bin shell -c /etc/odoo/central.conf -d central_db --no-http < tools/finalize_inventory_seed.py
INVENTORY_SEED_MANIFEST=/private/openings.json INVENTORY_SEED_APPLY=1 \
  odoo-bin shell -c /etc/odoo/central.conf -d central_db --no-http < tools/finalize_inventory_seed.py
```

One manifest can cover all completed stores. Omit stores still loading. Run the same manifest again to retry. Staff can now select the store in the branch POS. The authenticated writer claims only stores assigned to its replica and account. Central rechecks the seed, opens the ledger at serial zero and waits for the full snapshot acknowledgment. The branch retry job completes the handshake. A store with a previous cutoff report, conflicting identity or an active ledger keeps its existing enrollment workflow.
=======
Submitting the purchase posts supplier accounting and makes the invoice available in the branch POS receipt dialog. The branch POS requests its pending receipt count at opening and every 10 minutes. Central returns just the count for the tag, and includes the same count with each live receipt page while the dialog is open. Central checks the replica, designated purchase API user, store and reviewed revision. Approval locks the invoice and posts its stock and receiver confirmation in one transaction. Duplicate requests observe its saved state. The credit notice continues to reverse the received batch through the existing purchase and accounting workflow.

A verified store conversion may retain an outstanding legacy purchase movement with its original quantity, source and document references. The conversion assigns matching native unit metadata and a receipt key while keeping the invoice and movement pending. Physical receipt completes that same movement once; retries reuse it. A different quantity, source or native unit is rejected. Reload the central Python process after deploying this receipt support.

## Unified model gateway

Central is dev-migrate19, which already contains the imported central19 code.
Maintain Central changes here and apply branch client changes to branch19 only.
The API receiver, policies and server journal belong to ab_central_sync here.
The outgoing JSON-2 connector, download changes and ab_branch_gateway addon
belong only to Branch19. Central's existing connector and replication code are
preserved; release packages read client sources from the Branch19 worktree.

The optional version 4 model cycle and JSON-2 service use the same Central-issued
API key as inventory. Branches send X-Branch-Replica and their existing database
UUID; Central records their association automatically and applies existing
inventory-store restrictions. No branch-generated key, key-binding
screen or Connection Keys section remains. Model and field permissions, including
Assigned Records, are configured once for all branches in Shared API Models. See [API setup](API_SETUP.md) for staged activation, durable
requests, encrypted keys and replication acknowledgment. The existing version 3
inventory protocol retains its separate journal and stock workflow.

## Shared connection configuration

Branch19 configures inventory, model requests and replication through the same
ab_central_branch_connection.url, .database and .api_key System Parameters.
server_gateway enables model transport and ab_branch_gateway.capture controls
change queuing. No gateway Settings tab remains. The existing Operations >
Connect to Central action refreshes model policies and performs stock enrollment.
API keys encrypt using decryption_key from the server configuration; administrators
can select the shared key and use Action > Encrypt API Keys. Reconcile old server_*
connection values without changing database UUIDs or discarding pending requests.

## Employee identity in submitted bills

Central employee accid is derived from costcenter_id.code. Branch19 can serialize
that same existing cost-center code when its separate stored employee accid is
blank. Existing explicit accid values retain priority. Central resolves the
reference uniquely through the usual master checks. Neither employee identity
records nor stock/accounting data are rewritten by this serialization change.


## Verified local scheduling and Customer scope

The 2026-12-02 local cycle on restoreDb and abdin_replica_branch19 is documented
in [API cycle](API_CYCLE.md#verified-local-cycle-and-manual-retest--2026-12-02).
Branch19 uses its existing one-minute retry job, hourly stock snapshot job and
five-minute policy replication job. Automatic cron and the Branch19 reload were explicitly
approved and verified by a Central-only Doctor download. The local Customer
policy uses default_store_id for branch scope. Native POS Customer creation uses
the validated service path and supplies the required work phone. Existing
backend Customer ACLs remain read only. Cash payments/refunds remain on Branch;
Central receives their statuses and separately posts approved journal requests.


## Shared API model selection

Administrators choose an installed eligible business model through the searchable
Model Name picker. Labels include its business name and technical identifier;
other screens retain their existing model labels. Field choices update to that
model's permitted readable/writable fields. Switching models clears old field
selections and Assigned Records. Server validation still rejects unrelated or
protected fields. Existing stored model names and API policy payloads remain
compatible; selecting a model does not enable a business adapter or replication.
>>>>>>> Stashed changes

## Cancellation replay authorization

Pending native sales still require a system administrator and a reason for cancellation on the branch. Central accepts the existing sale_cancel event through the authenticated Inventory Writer only within the server-owned replay scope for that sale's store. Ordinary writer calls and client-supplied context do not grant cancellation permission. The central cancellation retains the authenticated writer in its audit fields, and normal pending-state, collection and stock-reversal checks remain in force.
