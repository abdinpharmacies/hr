# Callcenter and Branch Connection Guide

## Native Branch sales

Upgrade Branch `ab_branch_api` before upgrading Call Center `ab_sales`. Test each
Branch Connection using the Branch HTTPS URL, exact database name, replica
serial, shared Odoo store ID, and service key. The connection test verifies the
Branch identity and ID-only contract. Older Branch deployments must be updated
before accepting new Call Center requests. Check local Branch stock and the cashier
journal before rollout. The Branch must already
have its Central settings and credentials. Confirm the deployed Central supports
Branch document, inventory, and cashier delivery before enabling the pilot.

Call Center operators sign in with their employee PIN and select a store within
their assigned scope. Branch connection and posting readiness are checked when
they submit a sale or return. A Branch integration user with store, company, and stock permissions posts the sale. Branch records
the originating operator using the shared HR employee ID. Existing customers,
contracts, doctors, promotions, products, and units use their Odoo IDs as well.
An existing customer's default store is a preference; Branch still authorizes
the sale destination and checks access and applicable scopes for each record.
Missing or inaccessible IDs reject the request; POS never creates a replacement
customer. Explicit new-customer registration remains Central-first.
Phone lookup checks the local customer copy so registration can start even if
Central is down. The selected Branch durably accepts a new-customer request before contacting
Central. The request includes the invoice's delivery flag. **Check for
customer** reads the original request without registering again. **Retry
registration** sends the same request if Central has not confirmed it; **Retry
replication** uses the confirmed customer ID. Once Branch reports Central's
customer ID and code, Call Center verifies the exact active customer and
requested phone on Central and imports that ID locally. The customer can then
be selected for a bill while Branch replication is still pending. Branch still
validates or imports the same ID when the sale is submitted. A queued or
unconfirmed request is not a customer and does not enable posting a delivery
invoice. **Check for customer** can also complete the Call Center import after
a delayed Central confirmation.
Phone lookup includes archived customers. A unique match can be selected on a
bill by its existing ID without unarchiving it. Ambiguous matches require
review; this does not change the rules for new-customer registration.
Branch cashiers use their existing payment and refund
screens. A Branch-posted bill is **Pending** until the cashier posts the payment
or refund. **Saved** includes the corresponding cashier journal entry ID.
Central network failures leave delivery queued on Branch.

The **Store Balances** popup calls `ab_sales_pos_api.pos_all_branch_totals`,
following the production Call Center POS reader and employee-session checks.
That API uses Central's read-only
`ab_sales_sync_request.store_totals_for_stock_readers` method to display the same
all-branch stock report as Branch POS. Set
`ab_sales.central_url`, `ab_sales.central_db`, and the encrypted
`ab_sales.central_api_key` on Call Center. Central must authorize that key for
the Sales Stock API Reader. The product card's top balance comes from the
selected Branch API; its lower all-store total comes from Central. The popup
shows the selected store's live Branch balance first and keeps Central's value
visible when they disagree. Other store balances and the labeled all-store
total come from Central. Display balances never drive checkout stock or prices.
The popup has no request quantity controls. The product card labels a verified
stored Central total as **Cached** and shows a dash when none is available.
The POS dialog displays every branch in Central's validated report, including
branches without a local Call Center store record. It starts with positive
balances; operators can search by branch name or code and show zero-stock
branches. The selected store stays visible even at zero, as in Branch POS.
The browser saves a fully known Central report for this product and connection
scope for up to 24 hours. A timeout, connection failure, Central 5xx response,
or partial live report may show that report with a **Cached** label and age;
denied access, TLS failure, and malformed data never use it. This browser
snapshot is not shared across devices and never drives checkout stock. The
server log records a safe diagnostic category when the live request fails.

Call Center preserves the first submitted endpoint, database, store, integration
user, token, revision, and payload. It checks status before replaying a frozen
ID-only request. A confirmed rejection permits a corrected revision. Frozen
requests from before the ID-only cutover are not resent or rewritten; reconcile
them at their original destinations. Keep the original token and destination for unresolved
requests. Use Branch document IDs for new bills and E-Plus numbers for previously
posted bills.

Set **First Complete Native Sales Day** on each connection to the first entire
Cairo-local day owned by the native Branch feed. Retain earlier history and use
the existing date-range sync wizard for any needed backfill. Check pilot stock
and cashier delivery queues and Call Center unresolved submissions. If a pilot
fails validation, disable new Call Center writes for that Branch store and keep
cashier access open for its posted bills.

## Previous releases

The guidance below records the behavior of earlier releases.

API version remains **1**. All API methods require positive JSON integer `db_serial` and accept optional
keyword `store_eplus_serial`. Callcenter always sends the selected store serial. `store_serial` is rejected. URLs remain `/json/2/ab_branch_api/<method>`.
The branch implementation lives in `custom-addons/ab_branch_api`; the callcenter
adapter lives in `worktrees/callcenter/ab_sales`.

## Protected sale submission (19.0.3.7.0)

Upgrade branch `ab_branch_api` to 19.0.5.5.1 first, then callcenter `ab_sales`
to 19.0.3.7.0. Restart the relevant workers and reload each POS browser. Use
only targeted module upgrades. The provider must advertise
`sales_submission_guard: 1`; stale POS clients must reload before sending sales.

| Local status | Meaning | Operator action |
|---|---|---|
| PrePending | No protected submission has started | Edit and submit |
| Unknown | Branch outcome cannot be confirmed | Retry the same bill; edits are locked |
| Rejected | Branch confirmed a safe rejection | Correct and retry the same bill |
| Pending | Branch accepted an invoice with a positive E-Plus serial | Continue the existing branch cashier workflow |
| Saved | Branch confirms the saved invoice | Completed |

Before outbound HTTP, callcenter commits Unknown together with its original
request token, revision, exact encoded payload and pinned branch endpoint,
database and store identity. Timeouts, malformed results and generic RPC errors
retain Unknown. They do not authorize correction or another token. Retries of
Unknown ignore browser changes and send the frozen request. Changed data after
a confirmed rejection advances the revision while preserving both bill IDs and
the token. Each RPC log includes its request revision and actual outcome.

The local ORM guards header/line edits, copying, deletion, archive and identity
changes after an attempt; sudo alone cannot bypass these guards. Rejected bills
allow business corrections while keeping identity fixed. Existing ACLs, branch
rules and optional employee session permissions still apply.

The POS keeps unresolved bills in its cache, shows Retry and the diagnostic,
locks business edits and protects delayed promotion/contract callbacks. Reload,
focus and cache events query authoritative local/branch states; stale responses
cannot regress a newer attempt. Only confirmed Pending/Saved clears the cached
bill and reports success. Existing list/search status refresh can observe the
same records and never repost them.

Business operations communicate with branch Odoo through `ab_branch_api`.
The all-store balance read exception added in 19.0.4.1.13 is documented below;
it uses the existing central B-Connect connector. Promotions and contracts keep
their existing pricing logic; their modules are unchanged. Returns and customer
creation keep the older recovery adapter described below; sales now use this
guarded protocol instead of automatic replay after RPC errors.

## Provisioning

Provision existing users, business permissions, native Odoo API-key records,
replica metadata, and server configuration through your deployment system. The
addon creates no users, groups, bindings, or credentials. There is no branch
preparation wizard or dedicated API role.

Any active internal user with the required business permissions may connect
using their own key, including Settings administrators, access administrators
and an active superuser. User IDs and logins need not match across servers.
Inactive and portal/public users cannot call this API.

For provisioned native `res_users_apikeys` records, the owner must be the correct
**local branch user**. Store a native PBKDF2-SHA512 key hash in `key` and the first
eight raw-key characters in `index`, with `rpc` (or unrestricted) scope and the
intended expiry. Callcenter receives the corresponding **raw key**, never the
hash. Native Odoo verification checks owner activity, scope, expiry, and the
complete hash. A prefix alone cannot authenticate. No seeding implementation is
included in either addon.

## Identity mapping

| Value | Meaning |
|---|---|
| `db_serial` | Shared branch identity, equal to the branch server configuration and its active `ab_replica_db.db_serial` |
| `store_eplus_serial` | Selected store E-Plus serial; exactly one active sales-enabled store must match on the branch and belong to the replica Allowed Sales Stores (an empty list rejects) |
| Callcenter selected store | Chooses the active Branch Connection for that sale or return; no local replica/default-store mapping is required |
| Store Odoo ID | Local identifier; may differ between servers and from DB/store serials |
| `rpc_db` / X-Odoo-Database | Exact remote PostgreSQL database name, separate from DB serial |
| Product / invoice identifiers | Existing E-Plus identifiers; their meanings do not change |

The adapter derives `store_eplus_serial` from the connection's selected store;
no new connection field is needed. Store E-Plus serials must agree across servers.
Without an explicit selection, the provider uses its default sales store.
Connection/capability checks and product search may proceed without either;
store-specific operations require a resolved store. An invalid explicit selection
or invalid default rejects without falling back. Empty allowed-store lists deny
store-specific operations. The default uses `192.168.1.150`; other stores need `ip1`.

The branch uses its resolved store's E-Plus serial in stock and transaction
queries. Live stock and invoice ownership checks read committed source data;
posting revalidates through existing business workflows. Each query is scoped
to the resolved branch store.

## Callcenter setup

1. Configure one Branch Connection for each store employees can select during
   sales and returns. Use that branch server's DB serial; no matching local
   replica record or default sales store is required in callcenter.
2. In **Sales → Configuration → Branch Connections**, enter the store, DB serial,
   HTTPS branch URL, exact remote PostgreSQL database name, and raw API key.
3. Save and run **Test Connection**. Require **Ready** and **Success**. Review the
   returned store, user, expiry, and posting capability.

API keys are stored as plaintext in the callcenter database. The GUI masks the
stored value; only Settings administrators can access it, it is not copied or
tracked in chatter, and credential exports are blocked. Errors redact the key.
No branch-connection encryption configuration is required.

Replacing or clearing a key, or changing the URL, database, store, DB serial or
activation, invalidates verification. Test again before business use. Connections
without a key cannot be used even if an older release marked them Ready.
**Test Connection** and **Check Connections** run synchronously and manually.
Results and administrator alerts remain; there are no scheduled connection checks,
queued connection checks, or credential rotation actions. Inventory, sales-history
and submitted-invoice status synchronization retain their existing API schedules.

## Manual test checklist

After loading the updated addon code, target-upgrade `ab_sales` on callcenter
and restart its Odoo process so the form and renamed status are visible. If the
branch API changes have not yet been loaded, target-upgrade the branch addons
`ab_branch_api` and restart that process too. Never upgrade `base` for
this change.

1. **Connection:** enter Branch, DB Serial, Branch Odoo URL, Branch Database,
   and the raw native API Key. The database name is the remote PostgreSQL name;
   DB Serial must match the branch server config and its active replica record.
   Save and click **Test Connection**. Expect **Ready**, a successful last test,
   the correct **Verified Branch** and integration user. On failure, read **Last Test
   Message**. No E-Plus business operation is executed by this connection test.
2. **Branch selection:** configure a second connection if available. Neither
   connection needs a matching replica/default-store record in callcenter.
   Log in as a callcenter employee and select each branch in turn.
3. **Stock:** select a known product and check that displayed availability and
   prices correspond to the selected branch.
4. **Sale submission:** submit a small sale and verify the branch first creates
   its Odoo invoice as `prepending`, automatically runs the normal branch sale
   submission, and returns `pending` with a positive E-Plus serial. Repeat for
   the other branch and confirm the first branch does not receive that sale.
5. **Return preview:** select the branch and enter an existing saved invoice
   from it. Load the return lines and verify products, quantities, costs and
   totals. Loading creates/updates a return draft without posting a return.
6. **Full posting:** use a test branch and test E-Plus database. Verify the
   resulting sale is visible to cashier, complete it, and confirm callcenter
   synchronizes `pending` to `saved`. Submit a return there and verify its
   return/financial identifiers.
7. **Wrong identity:** change a connection's DB Serial to a different positive
   value and test it. Expect rejection. Restore the correct value and test again
   to recover **Ready**. Saving an identity or credential change requires fresh
   verification before business use.

The form shows connection essentials and the last test result. **Advanced
Settings** contains activation, the administrator responsible for connection alerts,
and request timeout. The duplicate connection name/code, raw remote store ID,
and extra success timestamp are not shown. Credential expiry appears only when
one exists. **Verification Required** replaces the old **Enrollment Required**
label; no enrollment wizard is needed.

## Request and response contract

```http
POST https://branch.example.com/json/2/ab_branch_api/get_connection_status
Authorization: bearer <raw native Odoo API key>
X-Odoo-Database: <remote PostgreSQL database name>
Content-Type: application/json

{"db_serial": 102, "store_eplus_serial": 7}
```

Every method validates the bearer credential again and requires its owner to
match the executing user. Session authentication alone is insufficient. Invalid,
revoked, expired, wrong-scope, or inactive-owner credentials fail. Inherited
`decrypt_password()` is private to RPC on `ab_branch_api`; internal connector
calls continue through the inherited implementation.

| Method | Additional arguments |
|---|---|
| `get_connection_status` | None |
| `get_capabilities` | None |
| `search_products` | `query`, `limit`, `offset` |
| `get_stock_lines` | `product_serials` |
| `submit_sale` | `token`, `payload` |
| `get_return_invoice` | `invoice`, `token`, `selections` |
| `submit_return` | `invoice`, `token`, `lines`, `notes`, `employee_ref` |
| `get_operation_status` | `token` |

Callcenter sends both identity arguments in addition to those listed above.
The callcenter has no E-Plus submission setting and sends no transport choice.
The branch first creates the sale as PrePending, then automatically runs its
normal sale submission logic. A normal successful response is Pending with a
positive E-Plus serial, making the invoice visible to the branch cashier.
Capabilities return `version`, `db_serial`, `store_eplus_serial`, `branch_store_id`, `store_name`,
and `methods`. Connection status adds `credential_id`, `expires_at`,
`user_id`, and `login`. No raw credential or hash is returned; no-expiry keys
return `expires_at: false`.

Read operations require sales/product read permissions. Sale submission requires
sale header/line read, create, and write permissions. Return preview and posting
require return header/line read, create, and write permissions as previews can
create or update drafts, plus sales/product read permissions. Individual operations
enforce their own permissions and record rules. Costs are returned to
eligible callers without a separate API cost flag.

Stock envelopes and rows, sale/return results and operation status include both
`db_serial` and `store_eplus_serial`. Callcenter validates both, including empty
stock/return responses. Return lines also retain invoice/store checks through
`sth_id` and `sto_id`. Product search retains its list response.

## Operations and rollout

Tokens belong to one user, store, and operation kind. Reusing a token from another
user/store is rejected; another user's status cannot be read. Completed unchanged
requests replay their result. Changed payloads fail; processing or uncertain
bill outcomes reconcile automatically inside the branch API on retry.
**Branch API → Operations** retains the audit journal for administrators.
Do not switch users or tokens to bypass uncertain outcomes.

There is no distributed transaction between SQL Server and PostgreSQL. Existing
branch workflows reserve operations before posting and retain transaction IDs
for reconciliation. Validation must mock E-Plus operations.

Deploy both addon changes together to clean installations. No compatibility
layer, lifecycle hook, migration, or automatic provisioning is shipped. Use only
targeted upgrades (`ab_branch_api` on branch and `ab_sales` on callcenter),
then provision/test connections before business use. This source change does not
deploy or execute live E-Plus writes.


## POS connection diagnostics

The callcenter POS checks the selected Branch Connection using the authenticated
`get_connection_status` API and verifies its DB serial. **Branch API connected**
means that Odoo and the credential are working; it does not test E-Plus. An API
failure shows **Branch API unavailable**, with the business error in a notification
and the badge tooltip. Changing the selected branch discards older status responses.

### Reused sales workflows and API SQL safety

The provider reuses branch `ab_sales_header._get_store_server()`:
configured default store → `192.168.1.150:1433`; another selected store → its
`ip1:1433`. Missing/unreachable endpoints fail. There is no `bconnect_ip1`,
`bconnect_ip2` or implicit API fallback. Existing credentials and drivers remain.

The provider owns its read-only `_read_store_stock()` helper and scoped inventory
and return-loading overrides in `ab_branch_api`. Sales price-cache updates stay
outside the reader. Reads are parameterized and store-filtered, use committed
data, and retain quantities, costs, prices and expiry. Return loading reuses branch
conversion helpers with normal ORM permissions and retained units and selections.
Existing sale/return business methods still execute posting. Branch `ab_sales`
source is unchanged; ordinary calls delegate to the original implementations.
The API return adapter filters the legacy inline invoice total/date reads without
copying external write logic. Branch query changes require an adapter review.

API SQL connections are isolated per database/user/store request. The endpoint is
pinned; opened connections are reused without reconnecting or replaying statements.
The scope resets and its connections close on exit. Callcenter never automatically
repeats an unconfirmed external post. The branch reconciles uncertain bill results
before allowing a retry with the same request.

Capabilities and Test Connection are independent of SQL availability. Without a
selected/default store, the API can return false store IDs and an empty store name.
Callcenter connection testing always supplies a store and requires a matching
resolved identity before marking the connection Ready. Each write checks model
permissions and stock readiness for the selected store.

Before rollout, administrators must manually uninstall `ab_sales_routing` where
installed and verify ordinary branch routing. No automatic uninstall is included.
Deploy branch `ab_branch_api` with this callcenter adapter (branch `ab_sales`
requires no change or upgrade), then restart
and retest connections. Validate using isolated databases and mocked external
operations; do not perform live E-Plus writes during implementation validation.

## Return employee identity

POS returns send the employee from the active employee session. The session
must belong to the current Odoo user and permit the return screen and selected
store. A session employee takes precedence over any form selection.

An Administrator submitting from the standard Sales Return form must choose
**Return Employee**. Other users must use an active employee POS session.
The selected employee and cost center must be active, with a cost center code
that identifies the same employee on the branch. The callcenter does not need
the branch employee's local Odoo ID or E-Plus serial.

Upgrade `ab_branch_api` on the branch and this callcenter `ab_sales` adapter.
The provider requires exactly one active branch HR employee
with an active cost center and a positive cost center E-Plus serial. It checks
that mapping before an invoice reservation or external invoice query. The
callcenter Administrator is separate from the native API-key owner, which must
be an active internal branch user; branch administrators are also eligible.

To test, submit a new draft without an employee and verify local rejection.
Select an employee whose branch mapping is missing and verify a branch mapping
error with no reservation. Correct the branch mapping through the normal
provisioning process and retry the draft. For actual posting use a dedicated
test E-Plus environment. Repeat through POS and confirm the logged-in employee
is used. Completed requests retain their normal replay protection; do not
change the employee or other payload data when retrying a submitted request.

Uncertain bill operations are reconciled by the branch API. Reservations are
released only after confirmed completion; conflicting evidence stays blocked. Completed identical requests replay even if
the employee is subsequently archived.

### Retire the old employee extension

If `ab_branch_api_return_employee` is installed, deploy its deprecated shell in
the same rollout and upgrade `ab_branch_api,ab_branch_api_return_employee`
together. Its validation and translations now belong to `ab_branch_api`.
Administrators may then uninstall the shell normally; existing API operation
records and validation remain. Fresh installations need only `ab_branch_api`.
Remove the obsolete directory in a later release after confirming it is
uninstalled everywhere. No hooks, automatic uninstall or migrations are included.

Deploy provider and callcenter contract changes together and retest connections.
Omitted `store_eplus_serial` uses the provider default when valid. Explicit invalid
selections never fall back. Callcenter always sends its selected store; there is
no automatic provisioning.


## API-only callcenter (19.0.3.5.0)

Business operations use the branch API. Starting with 19.0.4.1.13, the
all-store balance display is the sole direct E-Plus read exception, described below.
There is no direct external SQL posting, business-operation SQL fallback, or
transport-role selection.
The branch provider retains its E-Plus connection and owns automatic sale posting.
Response identifiers retain their branch API meaning; this release does not make
the branch backend independent of E-Plus.

### Deployment

1. Before upgrading, manually disable the former connection health/rotation
   scheduled actions and cancel unfinished jobs targeting the removed connection
   management method. Pause the callcenter service while performing the upgrade.
2. Target-upgrade branch **ab_branch_api**, then callcenter **ab_sales**; never
   upgrade base. No credential conversion, migration, hooks, historical import
   or automatic cleanup is shipped.
3. Remove the former server-role environment setting from the callcenter service.
   Retain queue-runner configuration and the encryption configuration key wherever
   other installed addons still need them. Do not uninstall shared dependencies
   merely because ab_sales no longer requires them.
4. Restart callcenter. Enter each existing API key manually, save, and run
   **Test Connection**. Require Ready and Success and inspect identity, expiry and
   posting capability before using the branch.

Active Branch Connections on active, sales-enabled stores define available remote
stores. Employee POS store assignments further restrict the selector. The first
eligible store by name and ID is the default; an already selected eligible POS
store remains selected. Connection verification is checked when a remote operation
runs. Local Replica DB store limits and its default do not control callcenter
operations or historical bill visibility. Branch-side Replica DB checks still apply.

Stock, price cache, product details, customer lookup/creation, sales and returns
use the authenticated branch API. The all-store balance dialog now uses the
main B-Connect read described below; individual refreshes still use branch APIs.
Branch API read failures retain cached values and mark them stale;
missing responses never become zero stock. Price-cache changes log old/new price,
store/product, user and refresh time. Customer cache records are mapped by stable
E-Plus serial and created through ORM when absent; no SQL lookup is performed.

Existing inventory, completed-day sales-history and invoice-status jobs use API
snapshots/batches. No new jobs are added. Inventory snapshots are validated before
applying or clearing absent balances. Sales-day replacement waits for every
required branch and affects only those authorized stores. Other branches and
failed-day history remain unchanged.

### Local bills (19.0.3.3.0)

The callcenter stores each sales header and its lines before requesting branch
submission. Local return headers and lines are retained as well. Browsing,
details and printing use these records, even while a branch is unavailable.
No historical branch bills are imported or reconstructed from RPC logs.

- **Bills** opens the native sales list/form. **Sales Return** opens the separate
  review-only return list/form. **Bill Wizard** keeps its combined sales/returns layout
  and is the only UI entry point for starting and committing a return.
- All three states are visible: PrePending, Pending and Saved. Local browsing
  and status synchronization do not depend on `is_callcenter_order`; that field
  remains protected metadata for existing submission workflows.
- A failed sale remains a local PrePending draft. Open it in Bills and use
  **Retry Submission**. The original request, branch database identity, posting
  payload and request token are retained. Submitted request contents are locked.
  The branch API automatically checks the original transaction before retrying:
  it returns an already-posted bill or safely reuses the same draft after a
  proven rollback. There is no automatic submission queue.
- A successful branch response supplies the local bill's status, branch bill ID
  and `eplus_serial`. Returns retain their submission response status and
  `sales_return_id`.
- The **Sales: Synchronize Branch Sale Statuses** cron runs every five minutes.
  It requests locally submitted PrePending and Pending sales by their original
  tokens, using `get_sale_statuses` in batches of up to 200. Matching includes
  branch database/store identity and branch header ID. Only validated lifecycle
  fields are updated; bill content is retained.
- Explicit wizard searches and changes to the sales list's search domain run
  the same status refresh before applying status filters. Initial browsing,
  pagination, details and printing do not require branch connections. Missing
  or malformed results and unavailable branches retain the previous status;
  searches still show local records with a warning.
- Saved sales and returns are not polled. Missing tokens, malformed results,
  invalid serials and lifecycle regressions leave the local record unchanged.
- Branch-assigned users are limited to their department/employee branches.
  Managers and Settings administrators bypass that assignment restriction.
  Unassigned Call Center users can see the server's authorized sales branches.
  Users without branch assignment or Call Center access see no local bills.
  Server Allowed Sales Stores restrictions still apply when configured.
- Bill headers and lines are protected by global record rules, including direct
  ORM access, wizard details and printing. Assignment changes invalidate cached
  rules. Local bills are archived rather than physically deleted.

The existing token-scoped API endpoint and five-minute cron are reused. The module
upgrade explicitly enables that cron and sets its interval to five minutes. Deploy
the paired branch API correction before target-upgrading `ab_sales` on callcenter;
do not upgrade `base`. Translation updates support both `ar` and `ar_001`. No
migration hooks or historical imports are installed.

Stock lookup, customer operations, return eligibility checks and submission
continue through the existing branch API. The only direct E-Plus exception is
all-store balance display (19.0.4.1.13); branch operations are not available offline.


### Automatic submission recovery (19.0.3.4.0)

For return API response failures, callcenter invokes `reconcile_operation`
using the original database/store identity and token. When the branch confirms
completion, callcenter repeats the original API method to obtain the stored
result with payload-hash validation; it does not create another bill. A proven
rollback preserves the original validation error and the draft for explicit
retry. An unavailable/busy branch keeps the bill and asks the operator to retry
the same bill later, without routine manual branch inspection.

Use **Bills → Retry Submission** for a retained sale. The branch handles all
external transaction checks. The five-minute cron and search refresh query
PrePending and Pending submissions by their original request tokens; they never
repost drafts.
Conflicting evidence and legacy returns without sufficient durable identifiers
remain blocked and require support rather than risking duplicate inventory or
cash changes. Customer-creation recovery is unchanged.

Deploy branch `ab_branch_api` 19.0.5.3.0 before callcenter `ab_sales` 19.0.3.4.0,
perform targeted upgrades/restarts, then retest Branch Connections. Tests use
disposable Odoo databases and mocked external writes; live deployment is separate.


Recovery diagnostics correction (19.0.3.4.1): callcenter preserves the original
submission error alongside any recovery failure. A reconciliation conflict is
not an E-Plus connectivity test. The branch correction in `ab_branch_api`
19.0.5.3.1 excludes invoice ID zero when the draft has no serial and reports the
specific reason for any remaining conflict. Keep using the original bill/token.


## Callcenter parity release (19.0.4.0.0)

This release targets a **clean callcenter installation**. Its per-draft storage
replaces the aggregate cache schema. Do not upgrade the existing development
database with this release; keep that database intact and provision a separate
database. No conversion, cleanup, or migration hook is included. Earlier upgrade
procedures above describe earlier releases, not this schema change.

Once a submission starts, its bill contents remain immutable in every outcome,
including rejected, unknown, pending, and saved. Retrying uses the original token,
revision, serialized request and branch/database identity. Corrections are new
business requests; retry never generates a replacement identity. Annotations are
append-only local records and never alter invoice notes or the submission payload.

Drafts have per-token revisions, employee scope, and serialized capacity admission.
Conflicting edits require reconciliation with the current server draft. Protected
submissions cannot be discarded by cache reset or treated as ordinary empty slots.
Optional printing uses local authorized invoices. Delivery consent depends on the
branch capability and remains owned by the branch provider. Promotion reports use
saved local callcenter invoices and totals recorded on first submission.

See [implementation and verification](doc/CALLCENTER_PARITY_2026_10_20.md) for the
feature mapping, paired API change, and rollout checks.


## Live all-store popup and saved balance cache (19.0.4.1.18)

All-store card totals, availability filters, product details, POS search results
and invoice-line totals continue reading `ab_sales_inventory` through unchanged
`_read()`. The Store Balances wizard uses private `_read_live()` on every opening,
regardless of cache age. It queries only the selected product from the main
B-Connect server explicitly configured by `bconnect_ip1`; it does not fail over
to `bconnect_ip2`. Opening never invokes a cache writer or changes balances,
prices, sources or timestamps. Delayed POS search refresh remains branch API
only and saves its selected-branch result to the cache as before.

The informational scope is every `ab_store` with `active=True` AND
`allow_transfer=True` (the existing field corresponding to “can_transfer”).
Both conditions are explicit, including when callers use `active_test=False`.
The shared selector applies to popup rows, live query store IDs, saved totals,
individual refresh eligibility and scheduled/manual all-store refreshes.
Archived or transfer-disabled stores are excluded; their saved cache records
are retained without contributing to the informational display or totals.
Branch registration, sales permission and employee
assignment do not narrow the informational aggregate. This does not grant access
to branch transactions. Missing/nonpositive E-Plus IDs remain visible as
unavailable and are excluded from source queries and totals without blocking
mapped stores. A missing cache entry is unavailable, not confirmed zero.

The existing `ir_cron_update_balance_per_pos` is explicitly enabled every four
hours on targeted module upgrade. Its `btn_update_balance_per_pos()` method reads
a consolidated E-Plus snapshot through the existing connector and persists known
product balances, replacing the former branch API fanout. That updater and its
schedule are unchanged by this release. The popup's former Refresh all action
and public `refresh_all_balances` endpoint have been removed. Only individual
branch refreshes persist results from the popup.

Central SELECTs are parameterized and branch-filtered, with at most 500 store
IDs per batch (and 200 product IDs per explicit product batch), on one connection.
The full cron snapshot avoids materializing a product/store Cartesian product:
it creates returned rows for known products and zeros previously cached rows
missing from a successful complete snapshot. Returned rows are checked for scope,
duplicates, invalid units and non-finite quantities before any cache write.
SQL Server `decimal(18,0)` product/store IDs are normalized to integers only
after verifying an exact positive whole number. Validation runs after leaving
the connector context so invalid data produces an Odoo validation error, not
the connector's generic database-error wrapper.
Committed reads without NOLOCK describe the central replica; the branch API
remains authoritative for branch operations. No external database writes occur.

Each cache entry has `balance_refreshed_at` (local save time) and `balance_source`
(E-Plus or Branch API). Existing `branch_refreshed_at` is a fallback for older
entries until refreshed; it continues to record the provider timestamp. The
popup initially displays E-Plus and its live fetch time; after fallback or an
individual refresh it displays the saved source and last refresh time. Legacy
duplicate snapshots are read once per product/store, choosing the newest, rather
than added together.

Scheduled writers skip entries saved less than one hour ago, rechecking while
holding the existing store lock. Foreground refreshes bypass this age rule.
Both sources reject a response if the cache was saved after the local request
started. A no-value-change PostgreSQL row update on the locked store supplies an
MVCC serialization barrier: an older repeatable-read transaction must retry,
including when the inventory cache was initially empty. This changes no branch
business value. Cache quantities are custom informational values, not Odoo's
system-managed stock fields. Central writes preserve API prices; branch API
writes retain existing price audit logging. Failed or incomplete snapshots
retain prior balances and freshness timestamps. Only complete successful
snapshots can zero existing rows missing from the response.

The existing default-store scheduled refresh remains branch API only and skips
when no default store is configured. It also observes one-hour protection; it
never falls back to all branches.

### Popup controls and scope

The module-owned `ab_sales_store_balance_rows` widget searches loaded branch names
and codes, including Arabic, without network requests. Search state survives a
refresh. Each row's Refresh button calls only that branch's fixed
`get_product_balances` API for the selected product and persists the validated
response. Only that row changes, using the accepted saved result even if a newer
concurrent save won. Reopening always queries main B-Connect again. Closing
rereads saved card/line totals: a live read alone cannot change those totals,
but a successful branch API refresh can. Failures retain values and allow retry;
superseded/closed popup responses are ignored.

The fixed popup API operation may read a transfer-enabled branch outside the
employee's sales assignment. Product access and wizard ACLs are required.
Every request rechecks active and transfer eligibility, a verified active API configuration,
branch/database/product identity, quantities and timestamp. General branch-client
and transaction permissions are unchanged. Unavailable API connections remain
visible with disabled buttons and explanations. Both Arabic catalogs contain
translations; no shared frontend component is patched.

### Live-read failure and timeout semantics

The popup query uses a two-second SQL execution timeout on the underlying
pymssql/ODBC connection, with two-second connection and validation settings.
This is not an end-to-end two-second UI deadline: connection probes and rendering
add time. The temporary query timeout is restored afterward. The live query
bypasses automatic reconnect/retry so a replacement connection cannot silently
lose its query deadline; a disconnect uses cached fallback. Shared connector
settings and scheduled/API timeouts are unchanged. If a bounded query cannot be
established, the popup falls back instead of issuing an unbounded SELECT.

All live batches must succeed and validate before missing mapped stock becomes
zero. Valid negative aggregates display as zero. Invalid/failed/incomplete reads
show an inline error and saved inventory balances with an explicit cached marker,
original source and saved timestamp. Missing cache is unavailable, never zero.
Product-access errors remain authorization failures. No branch API fanout occurs;
configured individual Refresh buttons remain usable. Negative cached values are
clamped for display only, without changing the stored value. Invalid negative
branch API responses retain the existing rejection behavior.

Duplicate positive store E-Plus IDs keep the lowest Odoo store ID as the live
mapping; other duplicate rows remain unavailable with an explanation. Unmapped
rows also remain visible and do not block valid stores. No mapping means no
external request. Active, transfer-enabled stores remain in scope even when
unregistered or unassigned; archived stores are excluded. Row explanations
replace the removed unmapped-store banner.

Live means freshly queried from main B-Connect, not proof that its underlying
branch replication has caught up. The timestamp records the read, not a source
stock-change timestamp. Reads remain committed and parameterized; branch APIs
remain authoritative for branch operations.

Validation uses an isolated database upgrade and mocked E-Plus/API responses;
no production restart, migration, hook or external database write is part of
this delivery. Deploy updated Python/assets through the normal release process
and upgrade only `ab_sales` in the target environment. The existing four-hour
cron behavior and one-hour scheduled freshness protection are unchanged.


## Bill Wizard return entry and completion (19.0.4.1.20)

Start returns through **Bill Wizard → select a sales bill → Return**. The Bills
form hides its Return button. Sales Returns and Sales Return Lines are review-only:
no creation, editing, duplication, inline edits or processing buttons. Existing
history remains available. The old New Return action opens review-only history,
so saved action links cannot open a creation form. These are UI restrictions;
existing backend employee/branch permissions and posting APIs are unchanged.

The module's shared Save-to-Commit form-toolbar override has been removed. The
Bill Wizard continues using the module-owned return client action, independent
of the readonly standard form views.

Commit closes the popup only after the returned record matches the current return,
has status `saved`, and supplies a positive integer `sales_return_id`. The saved
record is applied before closing and the success notification is shown once.
Errors, malformed replies and unconfirmed results keep the popup open. Selecting
a full return or loading lines does not close it. A UI close failure after posting
reports that the return was saved and cannot initiate a second submission.

Once submission is attempted, automatic draft abandonment is suppressed locally
for the popup, including the installed employee-access extension's direct cleanup
RPCs. A lost response may still represent a posted return; preserve that draft and
its existing request token for reconciliation/retry. Unsubmitted cancellation
keeps its existing cleanup behavior. No employee-access addon files are changed.

Closing the popup schedules a Bill Wizard list/details refresh without delaying
the close action. It preserves filters, page and the selected bill when still
available, obtains updated return indicators/eligibility from the server, and
ignores callbacks after destruction. List refresh failures retain the displayed
bill context and show a separate refresh warning; they never repeat submission.

Validate using mocked branch responses; never post a real return for this UI
change. Deploy through a targeted `ab_sales` upgrade and refreshed browser assets.
