# Branch API

On `branch19`, external sales posting is retired. Inspect `get_capabilities`
for the read-only methods available here. New branch sales and returns must
use the Odoo stock workflow in `ab_sales`. The older v1 contract below is
retained as a reference for integration history.

Version **1** uses native bearer API keys and existing
`/json/2/ab_branch_api/<method>` URLs. Every request requires a positive JSON
integer `db_serial` matching server configuration and exactly one active replica.
The key must belong to the executing active internal user, including Settings
administrators, access administrators and an active superuser. Inactive and
portal/public users cannot connect.
Business ACLs and record rules remain in force; no users or mappings are created.

## Native Call Center contract

Pass the shared Odoo integer `store_id` to native sale, return, stock, customer,
and status methods. `get_capabilities` returns `master_id_references: true` for
the ID route. Sales use the shared customer, employee, contract, doctor, and
promotion IDs, plus `product_id` and `uom_id` on lines. Stock snapshots and
completed sales days use `product_id`; returns keep the original Branch sale
and line identities plus the exact shared unit ID.

Branch validates the original record and applicable scope before posting.

### Customer references on sale submission

For `submit_stock_sale`, pass `customer` as `false` or supply an exact shared
ID, for example `{"branch_customer_id": 123, "code": "C123"}`. The optional
code must match that ID. Clients sending only an ID cannot check a local
customer against the caller’s code. Existing archived customers remain
eligible, and a preferred store does not restrict the sale destination.

When that ID is absent locally, Branch verifies the active customer on
Central, replicates just that ID through `ab_odoo_replication`, and checks
the caller’s access again before posting. Sales and replication must point
to the same Central database. Conflicting IDs or codes block submission.
Branch never substitutes a customer by phone, name or code.
`lookup_customer_v2` remains read-only.

If Central is unreachable and `can_retry` is true, retry the original token,
revision and payload. An unchanged rejected request returns the recorded
rejection. Use the correction workflow for a confirmed rejection.

### Customer registration from Call Center

`register_customer_v2` takes a request token and a `customer` object containing
`name`, `phone`, `address`, and a JSON boolean `is_delivery`. The selected store
is the request's `store_id`. Branch saves the request in its existing Customer
operation journal before it contacts Central. A failure leaves the request in
the journal, not in `ab_customer`. `is_delivery` describes the request and is not
sent as a customer master field.

`get_customer_registration_v2` only checks the original token in the same user
and store scope. Repeating registration with that token and the same payload
retries an unconfirmed request. Once Central confirms the ID, a retry only
imports that exact ID through the installed replication service, if available.
It does not register again. A successful import returns the same customer ID
for Central and Branch.

## Technical metadata from callcenter

Optional descriptive fields do not require their addons on the receiving branch.
Only allowlisted submitted fields missing from `ab_sales_header` or `ab_sales_line`
are stored in that record's `metadata` JSON field. Existing fields retain their
normal business validation and stable-reference resolution. Missing nonempty
`contract_id` or nonzero `total_invoice_discount` still rejects the invoice.

Metadata is server-managed, excluded from business views and restricted to
Settings administrators (`base.group_system`), including ORM reads and exports.
It cannot be supplied in invoice values or context defaults. It is a reporting
snapshot, never a set of branch foreign keys. No historical backfill is performed.

The callcenter sender adds this context alongside the usual header and lines:

```json
{
  "metadata_context": {
    "schema_version": 1,
    "source": "f88c35c8-b3d9-42b8-b36f-c45e5f65a823",
    "header": {
      "sales_channel_id": {"type": "many2one", "model": "ab_sales_channel", "ids": [15]}
    },
    "lines": []
  }
}
```

The example represents a header containing only `sales_channel_id`. Each actual
context has one descriptor per submitted field, and one descriptor object per
line in the same order. `uom_factor` remains separate transport data. Scalar
descriptors contain only `type`; relation descriptors also contain `model` and
`ids`. Normal header/line values continue carrying stable relation references.
Many2many references are arrays; relation commands are never sent over the wire.

A branch without the sales-channel addon stores:

```json
{
  "schema_version": 1,
  "source": "f88c35c8-b3d9-42b8-b36f-c45e5f65a823",
  "relation_models": {"sales_channel_id": "ab_sales_channel"},
  "values": {"sales_channel_id": [15]}
}
```

Many2one uses zero or one source ID; Many2many uses unique source IDs. Empty
relations use `[]`. Booleans, numbers and strings retain their JSON types and
explicit empty values. Selections use technical keys, dates ISO strings and
datetimes UTC ISO strings; unset dates use `null`. Omitted fields remain omitted.
The source is callcenter's `database.uuid`; test copies must not be registered as
independent reporting sources under the same UUID.

Deploy/upgrade `ab_branch_api` on the branch first, then `ab_sales` on callcenter,
and restart their workers. Installing `ab_sales_channel` on the branch is optional.
If installed, channel codes must match and native resolution still rejects missing,
inactive, ambiguous or inaccessible references.

The context is part of the immutable request hash. Existing frozen requests are
never rewritten. A legacy request that needs missing-field metadata must be
corrected and resubmitted through the existing rejected-bill revision workflow;
the receiver cannot reconstruct source IDs from codes. Legacy requests needing
no fallback retain existing behavior. Corrections replace metadata rather than
merge stale values. Historical metadata is not remapped if an addon is installed
later. No live invoice is automatically retried by this upgrade.

## Store selection and contract

All methods accept optional keyword `store_eplus_serial`. An explicit value
must be a positive JSON integer identifying exactly one active, sales-enabled
store. If omitted, the configured default sales store is used. Invalid explicit
selections and invalid defaults fail without choosing another store.

Every resolved store must belong to the replica **Allowed Sales Stores** and pass
caller read access. An empty allowed list rejects store-specific operations.
Odoo IDs may differ across installations; the selected external reference must agree.

| Method | Additional arguments | Requires a resolved store |
|---|---|---|
| `get_capabilities` | None | No |
| `get_connection_status` | None | No |
| `search_products` | `query`, `limit`, `offset` | No |
| `get_stock_lines` | `product_serials` | Yes |
| `submit_sale` | `token`, `payload`, `push_to_eplus` | Yes |
| `get_return_invoice` | `invoice`, `token`, `selections` | Yes |
| `submit_return` | `invoice`, `token`, `lines`, `notes`, `employee_ref` | Yes |
| `get_operation_status` | `token` | Yes |

Capabilities and connection checks need no SQL. With neither explicit selection
nor default, they return `store_eplus_serial: false`, `branch_store_id: false`
and `store_name: ""`. Capabilities do not certify an available SQL connection
or authorization for an unspecified store.

Capabilities/status, stock envelopes, sale/return results and operation status
include DB and resolved store identity. Stock rows include both identifiers;
return lines retain `sto_id` and `sth_id`. Product search retains its list result.
Callcenter always sends its connection store's external reference, and validates both
identities even for empty stock/return responses. No new connection field is used.

## Reuse branch sales workflows

Backend behavior belongs to the five `ab_sales/models/ab_sales_*_backend.py`
inheritance files. The API owns authentication, validation, pagination, response
formatting and transport journals; it has no connector inheritance, external SQL,
connection pool, cursor adapter or external transaction implementation.

- Header: batch stock, invoice statuses, native sale submission and observation-only recovery.
- Return: branch invoice validation, shared return-line loading, native submission and recovery.
- Inventory: complete branch snapshots and selected-product balances/prices through the native POS refresh/cache.
- Daily sales: explicit branch reads and shared query execution for the existing scheduled reader.
- POS: private branch scope, routing, connection lifetime and customer lookup/import/creation.

The private backend scope binds database, user and store and pins the existing
sales endpoint. It cannot be activated by client context flags. Read sessions
never reconnect or replay statements; posting uses fresh native transactions.
Outside that scope, ordinary POS routing and return loading delegate to `super()`.

Stock-critical reads use committed branch-filtered queries. Selected-product
refresh uses the existing bounded POS reader with committed reads; an incomplete
or failed refresh raises an unavailable error and retains cached values. Ordinary
POS informational refresh keeps its existing policy. Sales-line `inventory_json`
is populated from the batch reader without creating artificial lines.

The return loader reuses native unit-conversion helpers and the posting cursor
when called inside the native transaction. Branch checks, selected units and
quantities are retained. Return cursor adaptations are owned by `ab_sales`.
Submission still dispatches through the native sale/return actions, including
installed extensions. Recovery only observes committed transactions and updates
lifecycle state; it never posts a new bill. Legacy journal evidence remains
supported without passing API operation records into the backend.

## Employee validation and replay

A draft return requires an explicit `employee_ref`, normally
`{"costcenter_code": "employee-code"}`. Authentication, business access and token
ownership precede employee validation; employee validation precedes external
invoice loading and reservation. Resolve exactly one branch HR employee,
including archived matches for ambiguity checks. Employee and cost center must
be active; the cost center external reference must be positive. Posting uses that
employee, never a substituted API-key owner.

Tokens belong to one user, store and operation kind. Completed identical requests
replay even after employee archival. Changed payloads reject. Processing and
uncertain bill operations retain their reservations and reconcile automatically on retry through the branch API.
Existing recorded outcomes are returned with their authorized request identity.

## Rollout

1. Deploy the branch `ab_sales` helper files and API delegation changes together.
2. Upgrade branch `ab_sales`, then `ab_branch_api`, using targeted upgrades.
3. Restart deployed workers during the normal release window and retest the
   existing Branch Connection. Endpoint contracts and callcenter adapters remain
   compatible; the existing callcenter failure handling preserves stale balances.

No hooks, migrations, new models, synchronization jobs or external synchronization
at installation are introduced. Verification uses the development database and
mocked external operations; posting to the live external sales system is not part of the test run.
See `BRANCH_API_BACKEND_INDEPENDENCE_PLAN.md` for ownership and validation details.

The versioned sections below describe historical releases; the current backend
ownership and rollout instructions above supersede their API-owned SQL details.

## API-only call-center correction (19.0.5.0.0)

Only `ab_branch_api` changes on the branch. No SQL connector, branch sales source,
external database schema, hook, or scheduled job is changed. All SQL below runs
inside the authenticated branch request scope. Call-center access is HTTPS JSON-2.

Additional methods (all require `db_serial` and a resolved authorized store):

| Method | Additional arguments | Result |
|---|---|---|
| `get_product_balances` | `product_serials` (up to 200) | `data` with explicit zero balances, default prices, and `fetched_at` |
| `lookup_customer` | `phone` | Customer payload with external serial; no branch ORM customer ID |
| `create_customer` | `token`, `phone`, `name`, `address` | Idempotent branch customer workflow result |
| `get_inventory_snapshot` | `token=False`, `offset=0` | Fixed, committed inventory result, 200 rows per page |
| `get_sales_day` | `sale_date`, `token=False`, `offset=0` | Fixed result for one completed day, 200 rows per page |
| `get_invoice_statuses` | `invoices` (up to 200) | Current branch-filtered invoice statuses |
| `search_bills` | `filters={}`, `token=False`, `offset=0` | 20 call-center-created branch sales/returns per page |
| `get_bill_details` | `reference` | `bill` with header/lines and permitted actions |
| `update_bill_notes` | `reference`, `notes` | Authorized update and refreshed `bill` |
| `render_bill_print` | `reference`, `print_format='a4'` | HTML only; does not dispatch to a branch printer |

Every result retains database/store identity. Bill references contain
`db_serial`, `store_eplus_serial`, `record_type` (`sale`/`return`), and `record_id`.
The last identifier is opaque and valid only inside that database/store. Access
and record rules are rechecked on every detail, notes, and print request.

Bill filters: `product_query`, `product_serials`, `customer_query`, `date_start`,
`date_end`, `eplus_serial`, `document_type`, and `status`. All three statuses
(draft, pending, saved) are included by default, restricted to call-center-created
headers. Invoices found only in the external sales system are not included. Customer matching on returns stays within the selected branch.

Snapshots are user/store/kind scoped and expire after one hour. The existing
Odoo transient cleanup removes old storage; there is no new cron. Continue with
the returned token and `next_offset`; `false` ends the snapshot. Clients must
collect and validate all rows before replacing a cache. Missing/invalid unit
conversion rejects inventory retrieval rather than fabricating quantities.

`create_customer` uses the existing operation reservation/hash/outcome mechanism.
A processing/uncertain outcome requires reconciliation. Completed requests replay
only with the same payload. Credentials and customer data are not included in
call-center failure logs.

Deploy this provider before the matching call-center client and retest Branch
Connections. The client checks advertised methods and rejects older providers.
Runtime and HTTP validation use isolated databases; external write workflows are
mocked. No production deployment is performed by those tests.


## Call-center order status refresh (19.0.5.1.0)

`get_sale_statuses(db_serial, tokens, store_eplus_serial=...)` accepts at most
200 sale submission tokens. It returns `data` rows containing `token`,
`branch_header_id`, `eplus_serial`, and `status`, with the usual database/store
identity. Only completed sale operations owned by the authenticated integration
user and selected store are eligible; normal sale record rules also apply.
Unknown tokens, other users/stores, returns, uncertain operations, archived or
inaccessible orders are omitted. No operation is created or replayed by this read.

The service reads current branch Odoo status for draft/saved sales and checks
the external sales system only for the selected pending sales' invoice IDs. Missing external records are
omitted and must not clear, archive, or complete the client's previous status.
This API does not enumerate all branch invoices or replace the branch's normal
status job. Bill browsing continues through the separate search/detail endpoints.

Upgrade `ab_branch_api` before call-center `ab_sales` 19.0.3.1.0 and retest Branch
Connections. Existing submission tokens remain valid; no migration is required.


## Call-center bill origin (19.0.5.2.0)

Sales and returns now have a stored, indexed, read-only `is_callcenter_order`
Boolean. New `submit_sale` headers and API-created return headers are marked by
private server creation methods. Existing records stay false; no backfill or
migration is included. Copies lose the marker, ordinary create/import calls
cannot supply it, and ordinary writes cannot change it. Retrying an older sale
operation does not relabel its header.

`search_bills` restricts both document types by this marker and the authorized
store before building snapshots or totals. With no status filter, drafts,
pending bills, and saved bills are included. Operators can browse all marked
bills in their authorized branches, regardless of who created them. Existing
product, customer, invoice, date, document type, and status filters remain.
Details, notes, and printing enforce the same origin restriction. A return
must itself be marked; having a marked original sale is insufficient to expose
a branch-created return. Return loading and submission also require a marked
original sale in the selected branch, in addition to existing invoice checks.

Capabilities and connection status advertise `bill_scope="callcenter_only"`.
Old bill snapshot tokens are rejected. Empty results produce a valid zero-count
page. Browsing does not create sale-status polling operations; verified older
submission operations retain their existing status-refresh behavior.

Rollout: upgrade branch `ab_branch_api` first, then call-center `ab_sales`
19.0.3.2.0. Retest each Branch Connection and start a fresh Bills search. The
client refuses bill/return requests to providers missing this scope capability.
Validation uses isolated Odoo databases and mocked external connections only.


## Automatic bill recovery (19.0.5.3.0)

Callcenter continues to use JSON-2 API methods only. It never queries the external sales system.
`submit_sale` and `submit_return` reconcile an interrupted attempt before allowing
another post with the same token and payload. `reconcile_operation(db_serial,
token, store_eplus_serial=...)` checks an operation without posting anything.
It returns the usual identity/state/result/message envelope; `retryable` means
the branch proved the earlier transaction did not commit. `get_operation_status`
remains read-only. Customer creation retains its separate existing safeguards.

- A completed transaction returns the original branch bill and transaction IDs.
- A proven rollback restores the same branch draft, retaining sale lines/prices
  and the original request hash. The next explicit retry uses the existing
  posting workflow; there is no automatic loop or new submission cron.
- An offline or busy branch preserves the request for a later retry. Validation
  errors still need their underlying configuration corrected.
- Conflicting evidence blocks reposting and reports a support error. In
  particular, legacy returns without a durable precommit journal cannot be
  automatically declared rolled back. Legacy processing operations without the
  new lock protocol cannot be declared absent while an older worker may remain
  active. Never clear a reservation or change a token to bypass these checks.

Recovery uses committed, parameterized, branch-filtered reads. Sales are located
by `temp_col6 = db_serial * 1_000_000_000 + branch_header_id` and `sto_id`; header
and detail counts must agree. This does not depend on `is_callcenter_order`.
New returns journal both `sales_return_id` and `f_transaction_id` before external
commit and verify their invoice/store plus the return payment. These facts are
written by the existing branch methods. For API returns, their intermediate
commits are deferred until stock, cash, replication entries and repricing all
succeed on one SQL connection. A failure in any phase rolls back the whole
return; the ordinary branch workflow outside the API is unchanged. Recovery
does not repeat any stock, payment, replication, or financial write.

The branch commits the generated identifiers to its operation journal before
calling the existing SQL connection's commit. PostgreSQL session advisory locks
serialize a token across internal Odoo commits. A SQL Server session application
lock prevents recovery from racing a still-running external transaction after
an Odoo worker disconnects. Request cleanup rolls back unfinished SQL, explicitly
releases application locks (including for pooled ODBC sessions), closes
connections, and releases PostgreSQL locks. Recovery reads have a five-second
lock timeout and do not use dirty reads or automatic connection replay.

Deploy and target-upgrade `ab_branch_api` on branches first, then deploy and
target-upgrade callcenter `ab_sales` (19.0.3.4.0), restart the corresponding Odoo
workers, and retest Branch Connections. No external schema changes, migration
hooks, or extra scheduled jobs are introduced. Disposable-database validation
uses mocked external posting and failure injection; it does not post live bills.


### Recovery correction (19.0.5.3.1)

A missing invoice serial is not an invoice identifier: recovery now excludes
zero/negative IDs from its serial fallback. Previously, an unrelated zero-ID
header could produce a false conflict for a draft that had never been posted.
Real marker/serial conflicts, duplicate headers and incomplete transactions still
block reposting. Conflict responses now name the branch operation and exact
reason, and the branch log records that reason without customer or payload data.
The matching callcenter correction retains both the original submission error
and the recovery error instead of treating every recovery failure as an outage.
Deploy branch 19.0.5.3.1 and callcenter 19.0.3.4.1 with targeted upgrades and
worker restarts. Retry the existing bill and token; no record reset is required
for the zero-ID false match.


### Read-only bill access correction (19.0.5.3.2)

Normal sales rules intentionally make Pending/Saved headers and lines read-only.
The posting workflow sets Pending before the external commit; the recovery
journal must therefore read the generated identifiers without requesting write
access to the now-locked bill. Draft submission still requires normal header and
line write permission.

Recovery validates the operation owner, authorized store, and current header/line
read access before checking external evidence. It then uses the same narrowly
scoped lifecycle updates as posting: status, transaction IDs, submission token,
active flag and push result. Product lines, prices, employees and customer data
are never changed by recovery. Ordinary writes to Pending/Saved bills remain
blocked. No ACLs, record rules, groups or user memberships are expanded.

Upgrade branch `ab_branch_api` to 19.0.5.3.2 and restart its workers. Existing
requests can be retried using the same bill/token; a stale Pending value left by
the rejected checkpoint is repaired only after the branch verifies the outcome.
This correction requires no callcenter code change or additional user privileges.


## Automatic branch-owned callcenter sale posting (19.0.5.4.2)

`submit_sale` creates the branch Odoo invoice as `prepending` and immediately
runs the normal branch `action_submit()` workflow. Only that workflow may post
to the external sales system and promote the invoice to `pending` with a positive external reference,
which makes it visible to cashier. The callcenter sends no transport choice.

Callcenter users do not have to select a branch delivery employee. When a
callcenter delivery invoice has no explicit courier, the branch submission uses
the same external employee already resolved and validated as the invoice salesperson
to satisfy the external delivery record on the branch. An explicit delivery employee still
takes precedence. A failed post retains the branch draft and original request
token for reconciliation and safe retry. Authentication, payload hashing,
branch/store isolation, permissions, and completed-result replay remain intact.

Upgrade `ab_branch_api` before callcenter `ab_sales`, restart both services,
retest the existing Branch Connection, and submit a controlled invoice through
Pending and cashier Saved states.


## Guarded callcenter sales (19.0.5.5.1)

Deploy this provider before callcenter `ab_sales` 19.0.3.7.0, target-upgrade each
module and restart its workers, then reload the POS. The capability
`sales_submission_guard: 1` and result `submission_guard_version: 1` extend API
version 1; endpoint URLs and authentication are unchanged.

`submit_sale` accepts optional `request_revision` (default 1). Results include
`token`, `request_revision`, `branch_header_id`, `eplus_serial`, `status`,
`message`, `can_edit`, `can_retry`, and the existing database/store identity.
Unknown means the outcome cannot be confirmed; Rejected means a safe business
rejection. Only Pending/Saved with positive branch and external identifiers is a
successful submission.

Unknown retries must use the exact original token, revision, target and payload.
A confirmed rejection may accept a changed payload at the next revision, on the
same branch header and token. Completed requests replay without posting. The
operation records the current payload, prepared revision and earlier outcome
hashes; a failed correction is revalidated rather than posting previous lines.

New sales use the native `ab_sales` transaction guard and a dedicated connector
session with no automatic reconnect or statement replay. API preparation reads
retain the established connector factory for that isolated session. Session
locks protect operations across PostgreSQL commits. Promo/contract preparation,
permissions, UoM resolution and branch stock filters still run normally.

`get_sale_statuses` observes owned tokens only. Unknown records may be reconciled
against the existing committed branch invoice marker; this reads the external sales system and
never creates a sale or consumes stock. Missing, ambiguous, incomplete or
unavailable evidence leaves the outcome Unknown. Return posting/recovery keeps
its existing protocol.


## Optional callcenter delivery consent (19.0.5.5.4)

`get_capabilities` adds `delivery_notifications`: 1 only when the branch delivery
request model is installed, otherwise 0. The callcenter checks this capability
before offering notification consent. `submit_sale` accepts `delivery_notify` and
`delivery_instructions` in its existing header whitelist. Branch workflows retain
ownership of notification creation and delivery; callcenter has no bot credentials
or notification jobs. Ordinary sales omit these optional fields for older providers.

The endpoint signatures, identity validation, operation journal, payload hash, and
retry/reconciliation rules are unchanged. Apply this companion change to branch
providers before enabling callcenter delivery notifications. No live posting or
notification sending was performed during verification.


## Native Callcenter sales contract (19.0.5.8.0)

Version 2 requests use the configured Branch database serial and the unique
store `code`. `get_connection_status` and `get_capabilities` advertise version 2
and the supported methods for a code-scoped request. The Branch connection
must be verified after the Branch workers load this version. An
active replica must allow the requested store and the bearer user must have
normal model, company, and stock permissions.

`get_stock_snapshot_v2` accepts up to 200 product codes and returns stock and
batch sources from the Branch sales stock ledger. `get_sale_options_v2` resolves
the requested contract, doctor, and promotion by exact code or name and supplies
matching Branch IDs. Customer lookup and
idempotent creation use branch customer IDs or unique codes. A Callcenter sale
uses `submit_stock_sale` with a stable token, revision, mapped customer and
employee, branch choice IDs, product codes, quantities, unit factors, and prices.
Branch creates a Callcenter-origin Odoo sale and calls its native submission
workflow. The result reports the Branch sale ID, stock sync state, and posted
cashier entry ID. `pending` means Branch stock posted; `saved` requires a posted
cashier payment. Old version 1 write endpoints remain disabled.
An active internal Call Center key owner can post sales and returns through the
scoped Branch API request without the Sales Stock Operator role. The request
still checks the replica, allowed store, company, model permissions, and native
stock scope. Other callers retain the Sales Stock Operator requirement.

### Optional stock groups on native sale lines

When the version 2 `get_capabilities` or `get_stock_snapshot_v2` response reports
`sales_stock_groups: true`, the client may send a `selected_group` on each
stocked line of `submit_stock_sale`. Use the Branch batch `price` in the
product's default unit as `stock_price`, and its `expires_on` as `expiry`
(`YYYY-MM-DD` or `false` for undated stock). Do not derive the group from the
line's selling price or selected unit. Multiple lines may reference the same
product and select different groups. The Branch verifies the actual batch,
price and available quantity; do not send batch rows or allocation evidence.

`stock_mode` is optional and defaults to `stock`. For an explicit
`shortage` line, omit `selected_group` and provide the existing unavailable
reason. Branch validates actual shortage quantities and does not allocate the
line from another group. Lines that omit both optional keys keep the previous
behavior. Keep the original token, revision and payload on retry; do not add
stock-group fields to an already frozen attempt.

### Batch selling units

When `get_capabilities` advertises `stock_group_version: 2`, pass
`stock_group_version=2` to `get_stock_snapshot_v2`. Each product then includes
`stock_options` from the same pricing rules as Branch POS. A versioned option
includes `group` (`stock_price`, `expiry`, `batch_id`, `revision`) and
`package` (selling UoM `id`, category, factor and display name). Display the
option's `price` and `qty` in that selling unit. Submit `group` unchanged as
`selected_group` with `uom_id=package.id`. Other stocked options keep the
two-key group and catalog-unit behavior.

The versioned snapshot returns `balance: null` when its batch quantities
cannot be combined in the stated `balance_uom_id`. Use the individual
stock options for sales. `branch_batch_id` and `group.batch_id` refer to
the Central batch reference; a return's `branch_batch_source_id` is a
Branch-local ID. A stale or incompatible group must be refreshed and
selected again; do not change a frozen submission on retry.

For a settled Callcenter-origin sale, `prepare_stock_return` takes its Branch
sale ID and returns original line IDs, verified batch source IDs, remaining
quantities, units, and prices. `submit_stock_return` sends selected line and
batch source IDs, quantities, units, employee, token, and revision. Branch runs
the native stock return workflow. A posted cashier refund later makes its
status `saved`. `get_document_statuses_v2` observes owned tokens without
resubmitting them. An uncertain outcome must be reconciled by token before any
retry; a confirmed rejection may take one corrected revision.

Roll out the targeted Branch upgrade first, verify its stock ownership and
cashier schema, then upgrade Callcenter and retest the connection. Check stock
and cashier prerequisites and end-to-end payment and refund behavior before rollout.

### Native sales readiness and cashier status

Use the store code to call the version 2 endpoints. Test the service account’s
store, company, and inventory scope and confirm the connection reports
`stock_ready` before pilot writes. Enroll and initialize Branch stock and
configure the Central destination before rollout.
Native sale and return records enter their Branch cashier queues as Pending.
The payment or refund journal entry changes the document to Saved. Document and
stock delivery can remain queued while Central is unavailable.

Call Center reads the completed native sales day through `get_sales_day_v2`.
Pages are ordered by native sale-line ID. Quantities use the product category’s
reference unit. Use the date and the returned cursor for subsequent pages.
