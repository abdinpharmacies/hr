## Central unit repair verified — 2026-12-03

Central restoreDb completed the approved legacy-unit migration and targeted
upgrades. Inventory quantities, source prices, purchasing links and accounting
inputs matched their captured evidence. The original Model API request 33
completed once as Central Doctor 20 with no recovery JSON files. Doctor Need
Replication remains false. Central and Branch19 are running; the existing
Inventory connection and both legacy model-route aliases respond successfully.
See Central ab_central_sync/API_SETUP.md for the repair and private backup path.

## Current queue storage — database only

Model API requests are retained in ab_branch_gateway_request, like the durable
Inventory Sync database queue. Per-request JSON files and the export action
have been removed. Retry/status/replication behavior is unchanged. JSON remains
the HTTP payload and database field format. Historical recovery files are left
untouched. Earlier references below to file exports describe the old behavior.

<<<<<<< Updated upstream
# Inventory synchronization workflow

An inventory-only central server runs `ab_central_sync` for enrollment and the
v4 branch-scoped model API. Its v3 connection probe reports protocol 0: this is
a valid connection, not an activated POS ledger. V3 stock snapshots, purchase
receipts and sale replay require `ab_central_sync_native` on a central server
with transactional Sales. The passive Sales mirror is not a replacement.

## Connect a fresh branch and sell

1. Match the active replica on both databases. The branch Odoo configuration's `db_serial` selects the replica. Its serial and **Allowed Sales Stores** must agree with central by store code. Give the central API account **Inventory Writer** and access to the store's company.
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

# Inventory synchronization workflow — 19.0.5.1.2
>>>>>>> Stashed changes

## Ownership

Install ab_central_sync on central and ab_branch_sync on branches. Bills remain
in the branch for POS and cashier operations. Central owns the inventory ledger
and records the corresponding sale/return. Callcenter still calls ab_branch_api
on the branch. Cashier payments and accounting remain branch operations.
The branch does not install ab_inventory, ab_stock_integration, purchase receipt,
opening-balance or purchase-accounting modules. Staff enter all stock receipts,
opening balances and adjustments in central. Branches refresh posted batches from central and deduct local reservations that the download has yet to include.

The green **Store Balances** button looks up the selected product through the central `store_balances` API. An active cashier session opens the lookup from an assigned till. Central returns the store code, name and available quantity for every active store in the API account’s companies, including stores outside the replica and locations that do not sell at POS. The report uses the product’s default selling unit. It shows **Unavailable** when central has no confirmed quantity or the stock unit needs reconciliation.

The green stock badges on POS search cards and sale lines show the same all-store total in the product’s default selling unit. Clicking either badge opens the store breakdown. A ≥ prefix marks the sum of reporting stores when other quantities are unavailable. A dash means no quantity is available. The gray badge refreshes the bill store’s own stock.

Search by store name or code. Combine the stock status filter with **My POS stores** or **Other stores**. The total covers the visible rows when each has a reported quantity. Refresh reads central again and retains the search and filters. Stock allocation, purchase receipts and transfer actions still require their existing store permissions.

## Independent replication

Branch Synchronization installs and runs without ab_odoo_replication or
ab_odoo_connect. Prepare the local branch identity, assigned stores, products,
units and other required master records before connecting. The ab_replica_db
model belongs to ab_store and remains the source of branch routing metadata.

When installed separately, ab_odoo_replication continues importing its configured
sales master data from central. Branch Synchronization does not extend or control
the replication engine. Stock snapshots, local reservations and outgoing
synchronization operations remain owned by Branch Synchronization; do not add
them to master-data replication jobs. Existing replication installations and job
activation settings are unchanged.

Staff enter sales, returns and payments on the branch. On central, the Sales app provides configuration, reporting and synchronization review. Authenticated branch operations continue to post centrally under their enrolled store and API account.

## Connection and stock

Central authenticates an active **Inventory Writer** using an Odoo API key. The replica's **Allowed Sales Stores** and the writer's allowed companies determine which stores can be used. Keep the existing POS employee profiles on both sides.

An ordinary key works when the writer has one eligible replica in its companies or is already the designated API user for purchases or transfers on exactly one replica. Existing explicit Inventory Stores assignments continue to authorize those stores. If the writer serves several replicas, issue a separate key for each in Odoo's **Preferences → Account Security**. Enter `replica:<db_serial>` as the key description, for example `replica:29` for replica serial 29. Use the replica serial even when its store code differs. Issue the key as a central Inventory Writer with Settings access or existing authority for the replica's full sales-store list. The generated key authenticates only that replica's inventory endpoints. Revoking it or removing Inventory Writer access stops synchronization.

On the branch, enable developer mode and open Settings → Technical → Parameters →
System Parameters. Configure these existing keys directly:

| Key | Value |
| --- | --- |
| `ab_central_branch_connection.url` | Central HTTP or HTTPS URL |
| `ab_central_branch_connection.database` | Central Odoo database name |
| `ab_central_branch_connection.api_key` | Central Inventory Writer's API key for this replica |

Select the branch in the POS. The POS reads these saved parameters, verifies
central access and downloads the initial stock snapshot automatically, including
before employee PIN login. Opening or switching a bill waits for preparation
before loading stock; restored drafts use the same preparation. Setup does not
submit queued sales. A failed connection or incomplete download leaves selling
blocked, shows the failure in the central status tag, and can be retried there.

Administrators can use **Sync Now** in **Sales → Configurations → Branch Synchronization** to deliver queued operations and refresh stock. Synchronization managers can open individual operations there to review failures or retry delivery.

Enrollment ignores cancelled native invoices only when cancellation records include
the actor, timestamp and a non-empty reason. Local stock allocations, payments and
posted returns still require reconciliation. Never delete invoices or journal rows
to enable a connection. For a missing journal, restore verifiable central evidence
first; cancel abandoned invoices only after reviewing central counterparts and
using native cancellation/reversal workflows on the affected installations.

Changing, creating, renaming or deleting a connection parameter clears connection
authorization and stock readiness. Selecting a POS branch attempts setup again
using the new target or API key. Unchanged values and unrelated parameters do not reset the
connection. The module maintains these parameters; do not configure them manually:

| Key | Purpose |
| --- | --- |
| `ab_central_branch_connection.authorized` | Central connection authorization |
| `ab_central_branch_connection.ready` | Initial stock snapshot readiness |
| `ab_central_branch_connection.origin` | Connected branch database identity |
| `ab_central_branch_connection.stores` | Authorized store codes |
| `ab_central_branch_connection.connection_status` | Connection and stock synchronization status |

The optional `ab_central_branch_connection.pos_sync_interval_seconds` controls the
POS refresh timer (default 10 seconds). Changing this interval or internal state
does not clear authorization.

For an existing development installation, rename the old `ab_branch_sync.url`,
`ab_branch_sync.database`, and `ab_branch_sync.api_key` keys in System Parameters
to the corresponding `ab_central_branch_connection.*` keys, preserving their values.
If a custom `ab_branch_sync.pos_sync_interval_seconds` exists, rename it too to
preserve the interval. Then select the POS branch
to regenerate the five module-maintained parameters and download stock. Old parameter names are no longer
read; no automatic migration or fallback is provided. Renaming keys does not
change database UUIDs, replica serials, snapshots, or operation records.

There is no pairing code, per-replica secret, service-user login, CA bundle, or
certificate verification step. HTTP and HTTPS are supported; HTTPS certificate
verification remains disabled as requested. The configured replica identity
(`db_serial` in the Odoo configuration file) and replicated store assignments
remain routing/access metadata, not credentials.

Master-data replication uses a separate connection through `ab_odoo_connect`:
`server_address`, `server_db`, `server_user` and encrypted `server_password`.
Its URL/database may point to the same server, but its credentials and purpose
are independent. Do not replace those keys with the inventory synchronization keys.

Central posts as the authenticated Inventory Writer. The branch employee remains
bill metadata, and its replicated employee/profile must exist when employee
sessions are installed. A server-only trusted replay context authorizes this
transport without a central employee PIN or POS service-user configuration.
Ordinary branch POS and cashier session checks remain in force.

The replay grants the authenticated API user temporary access to only the selected
store. The normal sales methods still validate stock, prices, quantities,
promotions, returns and employee references. Record-rule caches distinguish replay
stores from ordinary requests using server-owned state, not RPC context flags.
No groups or user store assignments are written during synchronization.

The inventory ledger's `store_id` identifies the stock owner. New movements made
during authenticated central replay use the originating replica's `db_serial`.
Direct central movements use the posting server configuration. Serial values in
client create values or RPC context cannot override this server-owned attribution;
posted movement serials remain immutable and historical rows are not rewritten.
The journal retains the branch origin, token and store, and the authenticated
request validates the replica serial. Local database IDs are resolved through
stable store/product codes rather than trusted across databases.

The Inventory Stores section on the user form is hidden on central and branches.
This UI-only change retains the underlying field, saved assignments and existing
permission logic. It does not alter cashier or cash-shift rules.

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
central bill reference, and diagnostic details. The POS completes the draft after local approval. Review a subsequent central rejection in the synchronization journal. Existing callcenter responses
continue exposing sync_state and sync_message alongside their branch bill reference.

## Branch user access

Configure the central URL, database and API key once. The first POS or sales API request authenticates the replica. The first complete stock download enables offline checkout for that store. Internal sales users keep their existing POS employee permissions.

Automatic scope is the intersection of this installation's active replica's
Allowed Sales Stores and central's authorized store codes, with a matching
connected database UUID. It is added to any existing explicit inventory scope;
other native stores retain their existing checks. Sale and return headers/lines,
stock caches, backend records and related inventory rules use the same scope.
Changing connection credentials or replica assignments invalidates cached access.
Cashier payment/balance records retain the cashier's own-record restriction.

Existing sales ACLs, sales-prevention controls, employee POS session/profile
permissions, cashier roles, and administrator/manager rules remain effective.
The return-screen API uses the existing internal-sales user access; it does not
require an extra native-inventory role. Editing connection credentials remains an
administrator operation and synchronization-journal management remains restricted.
Central verifies the writer, the key's replica access, the store and its company on every request.

## POS opening and connection status

The branch POS header shows a compact central connection tag. Selecting a store
first checks internal sales access, the current replica assignment and the POS
service-user binding where installed. It can prepare the saved connection before
employee PIN login, without granting permission to sell or replay queued sales.
Authorization and the first complete stock download for the selected live store
run in one savepoint. Failure rolls back partial setup; only a full successful
download marks the installation ready. An already-ready selection avoids repeating
the first download. Concurrent UI preparation calls for the same store share one
request, and stale responses cannot switch a bill or refresh another branch.

After an active employee session is available, ordinary periodic synchronization
continues: verify central identity/protocol, deliver up to ten queued protocol-3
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
return the same result; modified payloads are rejected. The API key, Inventory
Writer role, active user, company, active replica and its sale-enabled stores are
checked on every request.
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
When a development branch database is assigned a different replica, retries skip
operations for stores outside the current replica. Historical operations remain
in the journal for reconciliation and are never replayed as the new branch.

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

## Branch purchase invoice receipt

Open **Purchase receipts** beside the central connection tag in the branch POS. The arrows and Refresh request one pending invoice for the selected store directly from central. An active POS employee session for that store and the role permission **View Purchase Receipts** are required. Enable **Approve Purchase Receipts** on the same role to confirm physical delivery. Central records the branch login and signed-in employee. The branch keeps receipt details in the open dialog only. The POS reads the active branch’s pending receipt count on opening and every 10 minutes. The tag displays the confirmed count in red, including zero. Opening, navigating or approving in the dialog updates the count from the same central response as the invoice details. The open dialog uses the same 10-minute timer. If another operator receives or changes the displayed invoice, refresh before reviewing the next one. Approvals require a connection. If the response is lost, refresh to see the current pending invoices. After a confirmed receipt, the approving till reruns its current product search and refreshes draft-line stock. For a priced item, the price badges show how much stock is available at each selling price.

## Central installation with a legacy purchase ledger

On dev-migrate19, upgrade Inventory when installing Central Synchronization so the Sales operator and Inventory Writer can resolve their inventory roles and store assignments. Replica setup and synchronization diagnostics are available under Sales → Configurations. Stores continue to use their configured sales backend. New purchase invoices select an active unit from the same product category as sales. The invoice defaults to the product’s purchase unit, falling back to its sales unit. Central records the selection and validates its exact physical equivalent for legacy stock and returns. Receivers see the recorded purchase unit. Historical documents retain their original units.

Selecting the POS store authenticates the API user and verifies the replica and store codes on both databases. A branch that supports legacy ledgers reports a successful connection with stock unavailable. It keeps queued transactions and cached stock, suspends delivery, and leaves native sales and purchase receipt approvals unavailable. Older branches require native inventory to enroll.

After conversion, select the store in POS again. The branch checks existing native documents and downloads a complete stock snapshot before enabling native stock operations.

## Native inventory for one enrolled store

A store can switch to native inventory while the same central database continues to serve legacy stores. The external cutover maps the legacy package to the product’s native reference unit. Every posted movement retains its physical smallest-unit count, store, source and document line. Products with unverified packages cannot be received or sold. For opening batches on hold, the branch has no sellable quantity.

The branch downloads the opening with a revision newer than its existing cache. The enrollment also identifies the last historical outbound serial. Delivery resumes after that serial. Older operations remain available in the journal for review. A full connection refresh obtains quantities, source identities, prices, costs and expiries from central.

Submitting the purchase posts supplier accounting and makes the invoice available in the branch POS receipt dialog. Central checks the replica, designated purchase API user, store and reviewed revision. Approval locks the invoice and posts its stock and receiver confirmation in one transaction. Duplicate requests observe its saved state. The credit notice continues to reverse the received batch through the existing purchase and accounting workflow.

<<<<<<< Updated upstream
## Confirm a shortage and return the sale

After a native sale with a shortage is accepted, its branch bill keeps the quantity issued at checkout. Open Sold Without Stock in the branch POS. The tag counts open lines when the POS opens and every ten minutes. Use the arrows to find the original bill and line. The Odoo user with Confirm Stock Shortages assigned to the store chooses the physically supplied batch, enters the quantity in the original sale unit, records the verification and clicks Confirm stock issue. The sales manager has read access. Central posts the issue and retains the branch user and movement in its shortage history. If the response is interrupted, click Check confirmation and retry. Open the settled original in branch Returns and load its lines. The branch fetches the confirmed additional quantities for that sale, in stock units, and converts the remaining entitlement to the sale unit. Earlier posted returns reduce the available quantity. When central is unreachable, a return can use the quantities already confirmed on this branch. Reopening the return online retrieves later confirmations. The usual return journal delivers the refund and stock return to central.

For example, sell five units when two are available. Receive three more and confirm one unit and then two in the branch dialog for the original sale. The maximum before earlier returns is now five. After a full return, verify that central restored two units to the initial batch and three to the later batch.

## Branch transfers

Install `ab_central_transfer` on central and `ab_sales_transfer` on each participating branch. Use the existing enrolled central connection. Each participating store needs its own active native ledger, verified product units and an active replica covering that store. Both stores must belong to the same company.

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

## First connection after a central seed (snapshot installations)

Once central has finalized the store's seed, select the store in POS using the saved branch connection settings. The branch checks its store for an existing stock cache, outgoing journal and stock-affecting POS history. A fresh store downloads its complete snapshot and verifies products, units and physical batch balances. The branch sends its database identity and snapshot acknowledgment. Its business documents start synchronizing with new transactions after **Ready**.

The branch retry job runs every minute. It resumes a failed download and acknowledges a previously saved snapshot. **Awaiting verified branch opening stock** means the store is still gated. If it persists, review **Issue** on central's Inventory rollout for that store. Existing branch activity needs the historical cutoff workflow.
=======
## Unified model gateway

Central is dev-migrate19. Install ab_branch_gateway for the shared model API
cycle. See its README for encrypted keys, durable requests, JSON-2 replication
and acknowledgment. The version 3 inventory workflow above retains its existing
journal and stock flow.

Inventory and model calls use the same standard API key issued on Central and
copied to the branches. Branches send X-Branch-Replica from their configured
db_serial and their existing database UUID. Central automatically retains that
association and applies existing store/company access. No branch-generated key,
manual key binding or Connection Keys section remains. Shared API Models defines
model, field and Assigned Records permissions once for all branches.

## Shared System Parameters

The inventory connection is also the model API and replication connection.
Configure ab_central_branch_connection.url, .database and .api_key only in System
Parameters. Enable server_gateway and ab_branch_gateway.capture there when needed.
The shared key is encrypted with the configured decryption_key. Select it and use
Action > Encrypt API Keys for existing plaintext values. Connect to Central in
Operations refreshes model policies before the existing inventory enrollment.
No Branch Model Gateway tab remains in Settings. Preserve database UUIDs and
pending journals; reconcile old server_* values before changing destinations.

## Employee identity in submitted bills

Bill references use employee accid when populated. If blank, the existing linked
cost-center code supplies the same accid that Central derives from costcenter_id.code.
Central still requires a unique master match. No name/local-ID fallback or data
rewrite is performed. Missing identities report their model and record ID.


## Verified local cycle and scheduling — 2026-12-02

The actual abdin_replica_branch19/restoreDb cycle passed with real HTTP delivery:
live receipt, fractional sale, payment status, return/refund status and a separate
posted accounting request. LOCAL261202P in store 176 closes at 11 boxes. Cash
payment/refund records remain on Branch; Central mirrors their statuses.

Branch gateway 19.0.2.1.1 validates the native POS Customer caller/store and policy
before service creation and supplies Central's required work phone. Ordinary
Customer backend ACLs stay read only. The local shared Customer policy uses
default_store_id for branch scope. Existing retry job 105 runs each minute and
existing model job 107 follows Need Replication every five minutes. The existing
stock snapshot job 106 refreshes hourly and passed its local action check. The duplicate
Doctor job is disabled. One cron thread and the Branch19 reload were explicitly
approved; a Central-only Doctor was downloaded by the actual scheduler. See the
Central ab_central_sync/API_CYCLE.md local section for permissions and manual
steps, and /tmp/local-api-cycle-20261202 for private backup and result evidence.


Central Shared API Models now provides a searchable model picker and related
readable/writable field choices. Existing model identifiers, permissions and
branch API messages remain compatible; no branch runtime change is required
for this Central configuration screen improvement.
>>>>>>> Stashed changes

## Cancellation replay authorization

Pending native sales still require a system administrator and a reason for cancellation on the branch. Central accepts the existing sale_cancel event through the authenticated Inventory Writer only within the server-owned replay scope for that sale's store. Ordinary writer calls and client-supplied context do not grant cancellation permission. The central cancellation retains the authenticated writer in its audit fields, and normal pending-state, collection and stock-reversal checks remain in force.
## Branch POS stock lookup

For `sales_stock`, Branch sends its configured `db_serial` and its existing origin with the Central Inventory Writer API key. Central scopes detailed stock to the matched active replica's active, sale-enabled Allowed Sales Stores. No personal Inventory Stores or Purchase receipt API user assignment is needed for this lookup.
## Online receipt and shortage actions

`ab_sales` owns the POS dialogs and calls the Central v3 endpoints directly when this addon is absent. With `ab_branch_sync` installed, the same actions retain its enrollment and connection checks. Neither path queues approvals offline. After an uncertain reply, refresh the receipt or check the original shortage request before retrying. Stock reads alone do not enable either write workflow.
Without this journal addon, Branch Sales lists posted shortage lines locally. The cashier selects a live Central batch per partial issue. The selection is saved before sending; after an uncertain reply, reopen the report to check the same request. An acknowledgment updates the line's history; only matching movement evidence in a stock snapshot releases its reservation. Central `ab_central_sync` handles this without receiving bills or installing Central Sales. Central purchase receipts separately require `ab_purchase`. Existing transactional journal installations retain their native v3 flow.
