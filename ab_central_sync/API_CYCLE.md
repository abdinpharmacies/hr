# Current model and inventory cycles

The current verified architecture, complete operation flows and recovery steps
are in [API setup](API_SETUP.md). Model calls use the separate v4/models namespace;
Inventory v3 remains unchanged. The following specification and December 2
results are historical and do not describe the current master save order.

# Branch and Central API cycle

## Status and ownership

The runtime model gateway, shared policies and replication acknowledgments are
implemented in ab_central_sync and ab_branch_gateway. This contract describes
their behavior and rollout gates. Activate them through targeted module upgrades
and reviewed replica/store access as described in [API setup](API_SETUP.md). The
existing inventory protocol remains version 3, documented in [workflow.md](workflow.md).
Employee fingerprints and attendance are deferred by user instruction.

dev-migrate19 is the authoritative Central branch after importing central19
code. All Central changes remain in dev-migrate19; branch client changes apply
to branch19. No separate central19 transfer is part of this workflow. Branches
connect independently to Migrate19 and never communicate directly with each
other. Preserve the current Central data, configuration and relationships.

Extend ab_central_sync and reuse ab_branch_sync rather than create an API per
business module. Keep inventory actions and their existing transaction,
reservation, snapshot and reconciliation semantics compatible.

## Shared model permissions

Each enabled model has exactly one policy shared by every branch. A policy
selects an installed model, its permission, readable fields, writable fields,
and Need Replication. Field selections use Many2many relations to ir.model.fields
restricted to the selected model. Only synchronization administrators manage
policies; connection users cannot modify them.

| Permission | Read | Create | Write | Delete |
| --- | --- | --- | --- | --- |
| Read Only | Yes | No | No | No |
| Read & Write | Yes | Yes | Yes | No |

Doctors (ab_doctor) and Customers (ab_customer) start with Read & Write. Other
reviewed models start with Read Only. Models without an enabled policy are
inaccessible. There are no per-branch model or field permission overrides.

Permissions do not replace branch/company record isolation, field groups, ACLs
or business validation. Shared master records may be available to all branches
only through an explicitly reviewed model adapter. Branch-owned records and
their child records must remain within the authenticated branch's scope.

Requested existing fields without read permission return JSON null. Unknown
fields fail validation. Forbidden fields cannot be used in search conditions,
ordering, relation traversal, aggregates or error details. Relation IDs and
display names receive the same scope and field checks as ordinary reads.

Reject the entire create/write request if any submitted field is forbidden.
Do not silently drop changes. Do not accept caller-supplied context, sudo flags,
method names, audit fields or branch ownership overrides. Related values must
resolve to records accessible through the reviewed adapter. Deletion and
relational commands that delete records are unavailable.

## Authentication and service boundary

Use the same Central-issued standard Odoo API key and connection parameters as
the existing inventory cycle. One Central Inventory Writer key may serve all
branches. Branches do not generate keys and require no separate key-binding
configuration, screen or Connection Keys section in Branches.

Every model request includes X-Branch-Replica with the configured branch serial,
plus the existing database UUID as origin. Central resolves the existing active
replica and intersects its allowed stores with the API user's Inventory Stores
and allowed companies. Managers' interactive bypasses do not expand this scope.
Store-native ledger origins must match the requesting installation.

Central automatically retains the serial/UUID association for request identity
and recovery. A known UUID cannot claim another replica, and an established
replica cannot silently change its UUID. This internal journal stores no key,
key fingerprint or per-branch key expiration. Central key rotation reuses the
same installation and pending requests.

Revocation, key expiry, inactive users and inactive replicas deny access,
to synchronization routes, including status, acknowledgment and replication.
An RPC-capable key for an Inventory Writer or enrolled user can also authenticate
ordinary `/json/2/<model>/<method>` requests. These use the user's normal Odoo
permissions, not the synchronization gateway's model policies or replica scope.
Replica-scoped keys do not gain RPC scope. The existing restrictions on XML-RPC,
JSON-RPC and API-key login sessions are unchanged.
Normal interactive password sessions are unchanged. Key management remains
standard Central Odoo user API-key management.

Outbound keys stored in System Parameters are encrypted with the existing
config-file key. A restricted Encrypt button handles existing plaintext once
and leaves already encrypted values intact. Missing keys or decryption failures
fail closed. Plaintext keys do not appear in forms, logs, results, journal
payloads or JSON recovery files. Decryption is an internal transport operation.

## Transport and request contract

Add a versioned model action family to the existing Central synchronization
controller. Reserve /ab_central_sync/v4/<action> for the new contract; keep v3
inventory clients functional. Supported actions are read, submit, status,
replication and acknowledge. Do not provide arbitrary ORM method execution.

Branch19 replication services used by ab_odoo_connect and ab_odoo_replication move to
JSON-2. They must apply the same Central credential, serial/UUID scope and shared policy checks.
JSON-2 is a transport change, not permission to invoke arbitrary model methods.

Every request uses Authorization, X-Odoo-Database and X-Branch-Replica headers.
The origin identifies the branch database UUID and must match its established
serial association.
Write requests contain these immutable business fields:

| Field | Meaning |
| --- | --- |
| version | Protocol version 4 |
| request_id | UUID generated once by the branch |
| origin | Enrolled installation UUID |
| model | Reviewed model technical name |
| operation | create or write |
| source_reference | Stable branch business-event reference |
| target_reference | Central reference for write; absent for create |
| values | Changes submitted to the model adapter |
| dependencies | Earlier request references required by this operation |

The server computes a canonical payload hash. Identity is scoped to the branch installation
and request ID; the business-event reference also prevents submission
of the same event under a fresh request ID. Reject reuse with different content.
Requested response fields are separate from immutable business content so
current permissions can safely project a saved result.

Read accepts model, requested fields, adapter-approved filters, stable ordering
and a page cursor. Enforce bounded pages and request sizes. Never return total
counts or references outside the authenticated record scope.

Responses include version, request_id where applicable, state, permitted result,
replication_revision where applicable, and a stable error code. Errors do not
expose private values, unrestricted exception text or SQL details.

| Error code | Meaning |
| --- | --- |
| unauthenticated | Missing, invalid, expired or revoked credential |
| forbidden | Model, operation, field or branch scope is unavailable |
| invalid_request | Invalid shape, field or value |
| identity_conflict | Existing identity has different business content |
| dependency_pending | A required earlier operation is not complete |
| business_rejected | Business validation failed without applying changes |
| retry_later | Temporary processing failure |

## Write and replication sequence

1. Save the outgoing request in the branch database in the same transaction as
   its originating local business event. Commit before network delivery.
2. Authenticate, validate permissions and resolve dependencies on Migrate.
3. Claim the request identity under a database uniqueness constraint. Concurrent
   deliveries must observe the same operation and business result.
4. Run the private adapter through approved business workflows. Atomically
   commit business effects, request result and durable replication work.
5. If no updates are required, report completed. Otherwise report
   pending_replication with the operation's required revision.
6. The requesting branch pulls its permitted updates, applies each batch
   durably, then sends acknowledge for that batch revision.
7. Central records the acknowledgment. Status returns completed only after all
   updates required by that request have been acknowledged.

Pending is a progress response, not final business success. The HTTP connection
does not remain open while the branch applies updates. This avoids making a
request wait for replication that its own client has not yet had a chance to run.

Use immutable event/batch identities and revision acknowledgments rather than a
single boolean cleared by the first consumer. Need Replication is a model-level
eligibility setting; durable work records track individual changes. Dependencies
and related records are replicated before consumers that require them.

Replicate only allowed values. Store explicitly reviewed computed values in
branch fields without requiring unnecessary computation modules. Read masking
must not write null over existing branch data: replication carries only its
authorized projection and distinguishes a real null from an omitted field.

Permissions are checked again for saved results and replication delivery.
Revocation prevents further delivery. An unsatisfied required revision stays
pending for administrator reconciliation; never claim completion by dropping it.

## Recovery and operation states

| State | Meaning and next action |
| --- | --- |
| queued | Durable branch request awaits delivery |
| uncertain | Connection failed; query status using the same identity |
| dependency_pending | Retry after required earlier events complete |
| rejected | No business effects; correct or reconcile explicitly |
| pending_replication | Central committed once; resume update delivery |
| completed | Central committed and all required updates were acknowledged |

After a timeout, check status before submit. If not found, resubmit unchanged.
If already committed, reuse its saved result and resume replication. Retry
transport and temporary server failures with bounded backoff; authentication
and validation failures remain visible instead of being retried indefinitely.
Unrelated operations may continue; dependent operations preserve their ordering.

Keep the database outbox authoritative. Export one credential-free JSON file per
committed request containing its model and immutable payload. Use temporary
files, flush/fsync and atomic rename in a restricted directory. Regenerate
missing files from the journal after restart. Do not send uncommitted or orphan
files, or reconstruct deleted business records automatically from files.

Keep journal and recovery records until completion and the agreed retention
policy permits archival. Never discard failed requests automatically. A branch
restart, missing recovery file or lost acknowledgment cannot repeat inventory,
payment or accounting effects.

## Business adapters and rollout order

| Plan | Deliverable | Gate before the next stage |
| --- | --- | --- |
| 2 | Verify transferred modules and inventory/UOM baseline | Isolated installation and regression evidence; explicit unit mappings |
| 3 | Shared policies, Central-key authentication, serial/UUID identification, encryption and controlled reads | Direct-access bypass and branch-isolation tests pass |
| 4 | Durable create/write, status, JSON recovery and identity protection | Duplicate and lost-response tests pass |
| 5 | JSON-2 replication, stored values, Need Replication and acknowledgment | One complete write/replicate/acknowledge cycle passes |
| 6 | Enable reviewed business adapters in batches | Each adapter passes its workflow and security scenarios |
| 7 | Combined regression and staged activation | Verify Migrate19 Central first, then Branch19, before activation |

In Plan 6, enable Doctors and Customers first. Then review products, contracts,
promotions and reports, employees and attendance, cost centers, inventory, and
accounting. All except Doctors and Customers start Read Only. A future
Read & Write configuration still requires the adapter to be implemented and
validated; changing the permission does not create a generic write capability.

Inventory continues through existing stock operations, not direct quantity
assignments. Accounting writes, when explicitly enabled, use approved validation
and posting actions. Keep prices, codes, barcodes and external identifiers under
their existing protections. External E-Plus/B-Connect databases remain read-only.

Match UOM by reviewed physical conversion and stable identifiers, never by
copying IDs or editing historical documents indiscriminately. Test smallest-unit
equivalence, rounding, returns, reservations and valuation before stock cutover.

Develop Central code on dev-migrate19 and client code for branch19. Test both
roles with isolated databases. Migrate19 is the Central baseline; no source
changes are applied to the former Central worktree. Preserve databases and
configuration. Back up before approved data transformations. Upgrade Migrate19
Central before compatible Branch19 clients. A rollback stops new delivery while
preserving committed requests and journals.

## Acceptance scenarios

The retained transactional regression scenarios are in
tools/api_cycle/verify_gateway.py. HTTP, concurrent delivery and branch recovery
checks use isolated databases; deployment checks must also pass for each site.

| Scenario | Required outcome |
| --- | --- |
| Two branches read the same enabled model | Both may use one Central key and use the same policy; branch-owned rows remain isolated |
| Read Only receives create/write/delete | Entire operation rejected with no business effects |
| Read & Write receives approved create/write | Existing ORM validation runs; deletion remains denied |
| Requested field is not readable | Value is null; filtering, sorting and relations cannot reveal it |
| One submitted field is not writable | Entire operation rejected atomically |
| Branch spoofs a serial, store, company or relation | No other branch's data is exposed or modified |
| Shared user calls business models directly | Gateway cannot be bypassed through any enabled transport |
| Key expires or is revoked before retry/acknowledgment | Further access denied; committed evidence preserved |
| Concurrent retries submit the same identity | Exactly one business effect and one saved result |
| Same request ID has changed business content | identity_conflict; original result preserved |
| Same business event uses another request ID | No duplicate business effect |
| Central commits but its response is lost | Status finds the result; the write is not repeated |
| Branch restarts or a JSON file is missing | Durable outbox survives and regenerates the file |
| Replication or acknowledgment fails repeatedly | Write stays committed once; final success remains pending |
| Updates and acknowledgments are delivered twice | No repeated effects and no cursor skipped |
| Permissions change before saved-result delivery | Current projection applies; no stale private values leak |
| Computed snapshot has an omitted forbidden field | Existing branch value is not overwritten by masking |
| Inventory/UOM conversion and existing receipts run | Physical quantities, valuation and existing workflow remain correct |
| Accounting validation fails | No partial journal or stock effects remain |
| Required business module is absent | No registry failure; unavailable adapter rejects cleanly |

Later stages include targeted module checks, English source and both Arabic
catalogs for UI strings, accurate changelogs, and aligned central/branch workflow
documentation. Do not use a base upgrade or ship development database migrations.


## Verified local cycle and manual retest — 2026-12-02

The requested cycle passed using the actual databases restoreDb (Central, port
4099) and abdin_replica_branch19 (Branch19, port 4094), including real HTTP calls
between them. This run used normal Administrator user 2 for business operations.
Separate fresh Odoo processes loaded each database; this was not a browser click
rehearsal. No E-Plus/B-Connect write was performed.

Database backups were verified before the test in the private directory
/tmp/local-api-cycle-20261202. That directory also contains the detailed stage
outputs, settings before changes and business-records.json. Test business records
remain available for inspection. Critical business records were not deleted.

### Cron purpose and current local setup

Saving a captured change commits its outgoing request and attempts delivery.
Cron provides unattended recovery when that delivery fails. It does not capture
records that were created before capture was enabled. Doctor 14544 was recovered
explicitly during this run.

- Existing Central synchronization retry job 105 runs every minute. It retries
  inventory/model outboxes and resumes snapshots/acknowledgments.
- Existing Central stock snapshot job 106 refreshes the stock cache hourly.
  Its real local action also passed. POS refresh/Sync Now can refresh it sooner.
- Existing cron_ab_odoo_replication job 107 now calls
  model.run_replication_schema() every five minutes. It downloads every enabled
  policy marked Need Replication. The duplicate Doctor-only job 108 is inactive.
- Branch19 max_cron_threads is now 1, following explicit user approval. Branch19
  was reloaded. A Central-only Doctor LOCAL261202PULL appeared on Branch through
  the actual scheduler, and the job recorded a completed run.
- Run Manually on the selected Scheduled Action executes the same action without
  waiting for its interval. Sync Now handles the inventory outbox and stock
  refresh; the model replication job handles periodic model downloads.

Cron uses the configured Central key. It does not create a branch key, change
model permissions, bypass business validation or make an offline purchase
receipt safe to approve. Physical receipt confirmation requires Central online.

### Corrections and configuration applied

Native POS Customer creation could not pass the Customer module's read-only
backend ACL. Branch gateway 19.0.2.1.1 now authorizes the caller's store, validates
input and the shared write policy, then creates/queues the Customer through the
service. The validated POS contact number also populates Central's required work
phone. Ordinary backend Customer creation remains read only.

The local shared Customer policy now uses Branch Stores with store path
default_store_id. All branches retain the same permissions and their Customer
rows remain separated. The local accounting header/line policies are enabled
for reviewed fields. Account/document-type references have explicit allowed
records. The existing Central accounting authorization now permits the automatic
journal document type and the two new test accounts. Existing account codes were
not changed; branch mirrors use the two new test account codes.

### Results available for inspection

| Item | Local evidence |
| --- | --- |
| Existing Doctor recovery | Code 14544 now exists on Central |
| Doctor create/update/retry | LOCAL261202DOC, LOCAL261202RETRY; completed requests |
| POS Customers | Branch IDs 502176 and 502177; the second validates the corrected creation path |
| Product and store | LOCAL261202P, store 176; Central product 105819, Branch product 104783 |
| Opening stock | Central opening 10060: 10 boxes at sale price 12 and cost 6 |
| Purchase and live receipt | Central purchase 354181: 2 paid + 1 bonus; stock becomes 13 only on receipt |
| Fractional sale/payment | Branch sale 3, Central sale 3: 1.5 boxes; collect 18 on Branch |
| Customer return/refund | Branch return 1, Central return 2: 0.5 box; refund 6 on Branch |
| Supplier credit | Central notice 68483: 1 box; posted journal 503270 balances 6/6 |
| Closing quantity | 10 + 3 - 1.5 + 0.5 - 1 = 11 boxes, confirmed on both sides |
| Separate accounting send | Branch draft 2, Central journal 503269: debit/credit 25; one posting |
| Negative accounting test | Branch draft 3/request 9: 25 versus 24 rejected with no Central journal |

Duplicate opening submission, receipt approval, sale submission, settlement,
return/refund and operation replay did not repeat their business effects.
A malformed/stale receipt revision could not receive stock. An outage preserved
the outgoing request and credential-free recovery file; retry completed it.
Other store stock and Customer reads were denied. The actual shared Central key
could not call business models directly through JSON-2. Other products' store
inventory matched the saved baseline. Both Arabic catalogs passed validation,
and the installed Arabic action label differs from English.

Protocol 3 keeps cashier payment/refund records and cash balances on Branch.
Central mirrors the collected/refunded document status; those events do not
create Central cash payments or automatic sales accounting entries. The separate
Send Journal to Central action creates a posted Central journal. These are
separate flows and must be checked separately.

Historical rejected requests remain as audit evidence, including the original
Customer revision that lacked a work phone and the intentional unbalanced
journal. Completed corrected revisions are separate immutable requests.

### Permissions before a manual test

| Person/task | Required setup |
| --- | --- |
| Connection, shared policies, requests and scheduled jobs | Settings/System Administrator; Synchronization Manager for the operation menus |
| Central API key owner | Active internal user, Inventory Writer, explicit Inventory Stores including 176 and allowed company; replica 1 allows store 176 |
| Purchase receipt API | The key owner must equal replica 1's Purchase receipt API user; local value is user 2 |
| Central opening | Settings access under the current opening ACL, with store 176 and a validated native package mapping |
| Central purchase/supplier credit | Purchase Manager or the applicable purchase/accounting role, plus accounting authorization for the automatic document type and supplier/inventory/VAT accounts |
| Branch POS | Existing sales role/access and allowed store; active employee profile with POS login, sale, cashier, return and return-screen permissions |
| Physical receipt | Purchase Receiver AND explicit Inventory Stores containing 176; a Manager role alone does not authorize approval |
| Journal submission | Settings exposes Send Journal to Central; both header/line write policies, allowed references, and Central account/document-type posting authorization |

The prepared test employee is LOCAL261202 employee: Branch employee 6779, access
profile 2843, stable cost-center code 0-LOCAL261202, allowed store 176. Open that
Employee Access profile as Settings user to view its generated four-digit PIN;
use it for POS employee login. Real employee login was tested without exporting
the PIN or session token. Configure another user's groups in Settings, never by
copying the integration key to ordinary users.

### Manual retest using the prepared product

The test product currently has 11 boxes. Reusing it once with the following
steps should close at 12 boxes. Keep a record of the starting quantity if you
repeat the cycle later. Do not resubmit completed purchase 354181 to receive
another three boxes; create a new invoice with a new document code.

1. Open Central restoreDb on port 4099 and Branch abdin_replica_branch19 on port
   4094. Use Administrator for setup. In Branch Synchronization > Operations,
   click Connect to Central, then Sync Now. Expect a successful connection and
   stock refresh for store 176. Confirm LOCAL261202P has 11 available boxes.
2. On Branch create a Doctor with a NEW code, for example MAN261202D1. Save,
   then change its phone and save again. In Branch Model Requests expect two
   completed requests and a Central reference. In Central > Central
   Synchronization > Unified API Requests and Doctors, find the same code and
   updated phone. No scheduled interval is needed for successful online delivery.
3. Open native POS, select store 176, and sign in as the prepared employee using
   the PIN from its access profile. Create a Customer with an unused valid
   Egyptian mobile number, an Arabic name and an address. Expect a completed
   Customer request and a Central Customer assigned to store 176. Reusing the
   phone in that store should find the existing Customer.
4. On Central open Purchase > Purchase Invoices and create a NEW invoice for
   LOCAL261202S supplier and store 176. Add LOCAL261202P with 2 paid BOX and 1
   bonus BOX, purchase price 6, sale price 12 and the LOCAL261202 zero tax. Set
   net invoice 12 and tax 0. Submit. Expect Pending status, a balanced posted
   purchase journal, and stock still 11 until the branch physically receives it.
5. On Branch POS open pending purchase receipts. Select that new invoice and
   approve receipt as Purchase Receiver. Expect Received. Refresh stock: 14
   boxes. Refresh/approve the same receipt again: it must not add another 3.
6. On Branch POS create a sale for 1.5 BOX of LOCAL261202P at price 12, using the
   new Customer if desired. Submit once. Expect Central inventory synchronization
   posted/accepted and available stock 12.5. In Cashier collect 18. Expect a saved
   bill and one Branch payment; collecting again must not create another payment.
7. Return 0.5 BOX against that saved sale. Submit the return, then refund 6 in
   Cashier. Expect available stock 13, a saved return on both sides and one
   Branch refund. Central shows the collected/refunded status.
8. On Central create a NEW supplier credit/notice against the received purchase
   for 1 BOX from its received source, with no bonus return. Submit. Expect stock
   12 and a posted 6/6 credit journal. Click Branch Sync Now or refresh POS stock
   and confirm the branch also shows 12. Repeating Submit must not deduct again.
9. On Branch create a new draft journal using accounts LOCAL261202D and
   LOCAL261202C and document type matching Central's accounting-journal type.
   Enter debit 25 and credit 25 with a distinct manual-test explanation. Use
   Action > Send Journal to Central. Expect a completed request and one posted
   25/25 Central journal. The Branch draft remains unposted. Sending again opens
   the same request. A separate 25/24 draft must be rejected without a Central
   journal or partial lines.
10. To check scheduled downloads, create another Doctor directly on Central.
    Wait for the five-minute model job or use Settings > Technical > Automation
    > Scheduled Actions > cron_ab_odoo_replication > Run Manually. Expect the
    Doctor on Branch. The retry job runs every minute for queued transport
    failures; administrators can also use Retry on the specific model request.
    Never recreate a business event merely because its result is uncertain.

These results cover the stated stock/Doctor/Customer/accounting cycle. They do
not certify every contract, promotion, report, attendance adapter or production
catalog conversion. Keep the existing staged rollout gates for those features.
