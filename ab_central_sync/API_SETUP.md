# Separate Model API — current architecture

**Store Balances:** `POST /ab_central_sync/v4/models/store_totals` takes `origin`
and a single product `code`, using the authenticated branch stock headers. It
returns only code, name and product quantity per active sale-enabled store,
including zero and negative totals, with the sales unit and UTC snapshot time.
An unknown product returns `found: false`, not a chain of zeroes. This aggregate
is chain-wide; it does not change the scope of `sales_stock` or any write action.

## Online stock confirmations

Core serves these authenticated `POST /ab_central_sync/v3/<action>` calls:
`pending_purchase_receipt`, `approve_purchase_receipt`, `pending_shortage`,
`confirm_shortage`, and `shortage_confirmation`. No offline commands are queued.
Use the enrolled origin, active replica, an authorized store and the replica’s
designated **Purchase receipt API user**, with Central **Inventory Writer** access.
The separate `sales_stock` read permission does not grant posting rights.

- **Purchases (`ab_purchase` installed):** submit the invoice, then release every
  pending purchase movement with **To Store**. Branch reviews the invoice lines and
  revision. Approval saves the existing movements and invoice in one transaction;
  it never duplicates the supplier accounting entry. Repeat approval returns
  `already_received`. Unreleased and previously saved purchases are not offered.
- **Shortages (no Central Sales addon required):** Branch lists its own posted
  lines with a verified uncovered quantity. Central receives an opaque line key,
  product, frozen unit/factor and original quantity cap—not an invoice. The review
  returns eligible live batches and a revision. Each online issue uses a stable
  request ID for that line and partial-issue sequence. Its journal and negative
  movement commit together. Status lookup/retry never creates a second movement.
  `sales_stock` includes per-line `shortage_reflected` credits for posted movements
  in the requesting binding only; old cached snapshots receive no new credit.
  Enable **Receive branch sales** only when you also want to receive bills.
- An inventory-only Central supports stock reads **and branch-owned shortage issues**.
  Only purchase receipts need `ab_purchase`. Existing transactional installations
  continue using their native v3 handler.

For `sales_stock`, Central authenticates the API key as an active Central Inventory Writer and matches the branch's `db_serial` to an active replica. Stock detail is limited to that replica's active, sale-enabled **Allowed Sales Stores**. The writer's personal Inventory Stores and the designated Purchase receipt API user are not required for this read. Existing origin binding and explicitly configured totals-only visibility still apply.

Inventory Sync retains /ab_central_sync/v3/<action>, its existing payloads,
stock posting, offline sales, cashier-status ownership and recovery journal.
The implementation verifies its source fingerprints and real business cycle.

Model operations use /ab_central_sync/v4/models/<action>, a sibling namespace
already covered by the existing synchronization credential scope. They share
Central URL, database, encrypted key, branch serial/UUID, authentication helpers,
authorization and the existing HTTP connector. No additional credentials or
connection configuration are introduced. Ordinary unrelated JSON-2 connections
remain supported. Old v4 and controlled JSON-2 model routes remain compatibility
aliases calling the same handler, with the same request identities.

## Model request cycle

Branch form/POS input -> commit ab_branch_gateway_request -> send JSON over HTTP to Central -> validate and save once -> optionally
replicate -> commit the Branch copy -> acknowledge. A local master is not created
before Central saves. Updates retain confirmed local values until replication.
Queued request data is stored in the Branch database and survives offline periods and restart.
A timeout resumes by status lookup with the same ID rather than another create.

Need Replication false means Central-only success: no new local business copy or
local update. Need Replication true applies readable snapshots, resolving related
records through mappings rather than copying database IDs. Missing related
records or required fields leave replication pending with replication_incomplete;
the Central write stays committed once. Computed values are retained in snapshot
JSON even when the calculation model is absent locally. A policy is not a new
business adapter: protected stock/product writes remain denied, and unsupported
schemas must be reviewed before writes/replication are enabled.

Existing local-first requests have central_first false and keep their payloads,
identities and original local references. Their delivery and acknowledgments
resume through the new transport without duplicating local records. Legacy
rejected local edits remain protected from overwrite. New rejected submissions
retain their values in the request and do not overwrite confirmed Branch data.

## Setup and independent operation

1. Upgrade Central ab_central_sync, then Branch ab_odoo_connect and
   ab_branch_gateway. Preserve UUIDs, keys, destinations and existing requests.
2. Keep the existing shared ab_central_branch_connection URL/database/key and
   configured db_serial. Retain server_gateway=True and capture=True for model
   submission. No additional connection panel or API key is required.
3. Configure Shared API Models permissions, fields, scope and Need Replication.
4. In Branch Model Requests use Refresh Model Policies. Model failures update
   only ab_branch_gateway.connection_status and retain cached policies; they
   cannot clear Inventory enrollment or readiness. Inventory Connect to Central
   continues its existing operation independently.
5. Existing model job 107 calls env['ab_branch_gateway_request'].run_model_cycle()
   every five minutes. Run Model Sync also runs model delivery and replication.
   Inventory retry 105 and stock job 106 retain their original behavior. No new
   cron jobs are added. Configure the existing model job during deployment.
6. Retry applies only to selected model requests. Per-request JSON file generation and the Export Recovery Files action are removed.

The queues remain separate: Branch ab_branch_gateway_request and Central
ab_central_sync_request for models; existing ab_branch_sync_operation and
ab_central_sync_operation for inventory. Model activity does not consume inventory
serials or change stock watermarks. Requests are retained in the database only;
there is no per-request filesystem export. Network payloads and database JSON
fields remain JSON. Existing historical files are left untouched and are not
used for retry. Preserve database backups and encryption configuration.


## Accounting safety

Send Journal to Central sends a draft header and nonempty lines through the
Model API. Central supplies branch ownership, validates account/document-type
scope and the key owner's accounting authorization, then posts atomically with
its normal business method. Repeated sends return the original request/result.
The Branch draft remains unposted; its replication never posts another journal.
Unbalanced or unauthorized requests leave no partial Central journal. Inventory
payment/refund events keep their existing status-only behavior on Central and
cash records on Branch.

## Verification and recovery — 2026-12-03 local cycle

Tests used restoreDb and abdin_replica_branch19, with backups verified before
upgrades. Interrupted metadata was reconciled by targeted upgrades; no database
restore, queue truncation, UUID reset, hooks or destructive migration was used.
Evidence and private backups are in /tmp/separate-model-api-20261203.

Passed checks cover offline create/update without premature local writes, both
replication settings, acknowledgment outages, missing JSON regeneration, failed
JSON export, concurrent duplicate submissions, modified-payload rejection,
accepted/pending legacy requests, computed snapshots, unauthorized status access,
and legacy rejected-edit preservation. Accounting includes valid 25/25 posting,
25/24 rejection, repeated posting requests and original saved-result recovery.

The actual Inventory cycle started at 11 boxes: purchase receipt +3, sale -1.5,
customer return +0.5 and supplier credit -1, closing at 12. Collection 18 and
refund 6 remained on Branch; Central mirrored their statuses without cash
payment records. Duplicate events caused no extra effect and other product
stock was unchanged. Model API calls were deliberately unavailable during the
sale; Inventory still succeeded. A separate real offline sale and collection
also queued and reserved stock correctly, recovered through the original
inventory protocol, and were reversed with a return/refund to leave stock
unchanged at 12 boxes.

UI controller tests cover pending/Central-only/replicated/rejected outcomes and
both POS Customer entry points. Odoo backend JavaScript assets compile. A live
browser was unavailable, so these results do not claim interactive browser-click
verification. Both Arabic catalogs and installed labels are checked separately.

Database dumps were fully read through pg_restore without executing restored
SQL. Recovery JSON and encryption configurations were also backed up privately.
On recovery, restore the correct database/configuration, reconcile the addon
version with a targeted upgrade, regenerate missing files from database entries
and resume by original request ID. Ignore orphan JSON files newer than the
restored database. Do not rotate identity or recreate uncertain business events.

The original Doctor Need Replication setting was false and is restored after
controlled tests. Enable it explicitly if Doctor copies are required on Branch.

## Database-only model queue — 2026-12-03

The current Model API no longer writes per-request JSON files. This supersedes
the historical file-recovery tests above. Delivery, retries, immutable request
IDs, replication and acknowledgment remain database-backed. Old export files
are preserved; no file import or directory scan is used to resume operations.

## Database-only verification status — 2026-12-03

Branch gateway 19.0.3.1.1 was upgraded and Branch19 reloaded. Python/XML parsing,
both Arabic gateway catalogs and the existing form/POS controller checks pass.
The tagged Doctor request remains durable in the database across separate Odoo
processes after simulated network failure and actual Central HTTP failure. No
per-request recovery file is generated, and the export action is removed from
the database view. Existing request identities and retry/replication methods
remain unchanged apart from removing the export call.

The initial end-to-end test was blocked by the Central schema mismatch:
ab_store_native_ledger.rollout_id was absent. The approved repair below resolves
that blocker and preserves the retained request identity.

## Approved Central unit repair and successful retry — 2026-12-03

The Central upgrade exposed an earlier source-unit change from ab_uom to
ab_product_uom. PostgreSQL was adding a foreign key, rather than deleting a
product source. The read-only map covered 2,818,839 sources, including 1,544,293
references whose numeric unit IDs needed to change.

Central was paused and a dedicated PostgreSQL dump was fully read with
pg_restore before conversion. The guarded external unit tool retained original
unit definitions, product unit positions and source references in the private
m19_uom_evidence schema. It reused already-created conversion columns only after
confirming they were empty. No source, inventory movement or accounting record
was deleted, and no movement was reposted.

Targeted upgrades completed for ab_product, ab_product_source, ab_inventory,
ab_purchase, ab_eplus_replication, ab_stock_integration and ab_central_sync.
Translation and access-control merge markers were resolved while preserving
both feature sets. Both Arabic catalogs passed msgfmt checks; the installed
Shared API Models action differs between en_US and ar_001.

Post-upgrade fingerprints matched all captured inventory, source quantity and
price inputs, product selling defaults, purchasing links and amounts, native
store configuration and accounting inputs. This included 2,948,342 inventory
movements, 2,818,839 sources, 494,689 journal headers and 2,300,813 journal lines.
The native fixture stock remained 12. Central restarted using its original
configuration, and Central/Branch19 login endpoints returned HTTP 200.

The original Branch request row 33 completed as Central Doctor 20. Repeating
its original request ID returned one Central record; no JSON recovery file was
created or modified. Doctor Need Replication remains false, so this request has
no local Doctor copy. Backups, guarded tool and private evidence are retained
under /tmp/central-uom-upgrade-20261203; preserve the directory outside Git.
## Offline sales

Use the existing authenticated `POST /ab_central_sync/v4/models/<action>` route
with `Authorization: Bearer …`, `X-Odoo-Database`, `X-Branch-Replica`, and the
branch database UUID in `origin`. The v4 `connection` response lists supported
`sales_actions`. V3 inventory protocol 0 does not disable these v4 actions.

- **`sales_stock`**: send `codes` (1–200 stable product codes), optionally
  `store` (one authorized store code). Without `store`, get one consistent
  snapshot across visible stores. Only the binding’s allowed stores include
  batches, source IDs, expiry, price, cost and revision. To share *totals* for
  other active sale-enabled stores, a Settings user enables **Share other store
  totals** and selects **Additional stores for totals** on that replica. An
  empty list grants no extra visibility. `balance` is the nonexpired saved balance in the product's selling
  unit; batch quantities and prices use the reference unit. A missing code is
  not a confirmed zero. `allowed` and `visible` give the complete current scope,
  including when requesting one store.
- **`sales_receipt`** (optional `ab_sales` receiver): receipt is unavailable
  until the receiver is installed and **Receive branch sales** is enabled on
  this replica. Only then does `connection` advertise the action. Send `event` containing version `1`, origin, store,
  UUID `token`, positive branch `document` ID, `kind`, finite `amount`, and
  `lines`. A sale or return includes positive line quantities and conversion
  factors, unit names, local line IDs and product codes. Sale lines include
  `price`; return lines include `original_line` from the original invoice.
  Payments, cancellations and returns
  reference the sale token via `parent`; refunds reference the return. Send the
  original event unchanged after an uncertain response. Central returns the
  same `reference` and `state: received` for an identical retry. A changed
  payload or a second token for the same document event is rejected.

Receipts appear as `branch_sales_report` in **Inventory → Central
Synchronization → Unified API Requests**. The receiver saves the branch invoice
or return with its lines in the same transaction. These read-only documents
do not post cash or stock movements. If a separately approved inventory workflow
posts a movement with `header_ref = branch-sale/<sale event UUID>`, the next
allowed-store snapshot includes its net reflected reference-unit quantity for
that product and binding. A reporting receipt by itself never confirms stock.
