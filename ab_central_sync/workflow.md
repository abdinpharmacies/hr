# Inventory synchronization workflow — 19.0.5.1.0

## Ownership

Install ab_central_sync on central and ab_branch_sync on branches. Bills remain
in the branch for POS and cashier operations. Central owns the inventory ledger
and records the corresponding sale/return. Callcenter still calls ab_branch_api
on the branch. Cashier payments and accounting remain branch operations.
The branch does not install ab_inventory, ab_stock_integration, purchase receipt,
opening-balance or purchase-accounting modules. Staff enter all stock receipts,
opening balances and adjustments in central. Branch sales use the central snapshot
and durable local reservations; an unenrolled native store cannot post a sale.

## Connection and stock

The only authentication credential is a standard Odoo user API key (RPC scope).
On central, assign the user the **Inventory Writer** role and explicit
**Inventory Stores**. Active users can access only the intersection of their
inventory stores, allowed companies, and the requested replica's sales stores.
The role is not granted to administrators automatically. Revoking the key or
removing the role removes transport access.

In branch Settings → Branch Synchronization, enter the Central URL, Central
Database, and Inventory Writer API Key, then click Connect to Central. The button
saves these values, verifies access, and downloads the initial stock snapshot.
There is no pairing code, per-replica secret, service-user login, CA bundle, or
certificate verification step. HTTP and HTTPS are supported; HTTPS certificate
verification remains disabled as requested. Changing the target or key requires
Connect again. The existing replica identity (db_serial, 102 for this branch)
and replicated store assignments remain routing/access metadata, not credentials.

Central posts as the authenticated Inventory Writer. The branch employee remains
bill metadata, and its replicated employee/profile must exist when employee
sessions are installed. A server-only trusted replay context authorizes this
transport without a central employee PIN or POS service-user configuration.
Ordinary branch POS and cashier session checks remain in force.

Before approving a connected sale, refresh its products from central. Network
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
return the same result; modified payloads are rejected. The API key, Inventory Writer role, active user, company, replica and explicit
inventory-store scope are checked on every request.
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

## Snapshot replacement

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

In branch Branch Synchronization, open a protocol-3 outgoing operation and click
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

On dev-migrate19, upgrade Inventory when installing Central Synchronization so the Sales operator and Inventory Writer can resolve their inventory roles and store assignments. The Operations and Branches screens are available for administration. Stores continue to use their configured sales backend. New purchase invoices select an active unit from the same product category as sales. The invoice defaults to the product’s purchase unit, falling back to its sales unit. Central records the selection and validates its exact physical equivalent for legacy stock and returns. Receivers see the recorded purchase unit. Historical documents retain their original units.

Connect to Central authenticates the API user and verifies the replica and store codes on both databases. A branch that supports legacy ledgers reports a successful connection with stock unavailable. It keeps queued transactions and cached stock, suspends delivery, and leaves native sales and purchase receipt approvals unavailable. Older branches require native inventory to enroll.

After conversion, use Connect to Central again. The branch checks existing native documents and downloads a complete stock snapshot before enabling native stock operations.

## Native inventory for one enrolled store

A store can switch to native inventory while the same central database continues to serve legacy stores. The external cutover maps the legacy package to the product’s native reference unit. Every posted movement retains its physical smallest-unit count, store, source and document line. Products with unverified packages cannot be received or sold. For opening batches on hold, the branch has no sellable quantity.

The branch downloads the opening with a revision newer than its existing cache. The enrollment also identifies the last historical outbound serial. Delivery resumes after that serial. Older operations remain available in the journal for review. A full connection refresh obtains quantities, source identities, prices, costs and expiries from central.

Submitting the purchase posts supplier accounting and makes the invoice available in the branch POS receipt dialog. The branch POS requests its pending receipt count at opening and every 10 minutes. Central returns just the count for the tag, and includes the same count with each live receipt page while the dialog is open. Central checks the replica, designated purchase API user, store and reviewed revision. Approval locks the invoice and posts its stock and receiver confirmation in one transaction. Duplicate requests observe its saved state. The credit notice continues to reverse the received batch through the existing purchase and accounting workflow.
