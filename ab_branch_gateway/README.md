## Current queue storage — database only

Model API requests are retained in ab_branch_gateway_request, like the durable
Inventory Sync database queue. Per-request JSON files and the export action
have been removed. Retry/status/replication behavior is unchanged. JSON remains
the HTTP payload and database field format. Historical recovery files are left
untouched. Earlier references below to file exports describe the old behavior.

## Current separate Model API — 2026-12-03

Model operations now use /ab_central_sync/v4/models/<action>, sharing the existing
connection and security helpers. Masters are queued before Central save and
appear/change locally only through enabled replication. Inventory routes and
business files remain unchanged. Model policy refresh and recovery are separate
from Inventory connection/retry. See Central ab_central_sync/API_SETUP.md for
current operation flows, compatibility, model job configuration and recovery.
Earlier local-first master descriptions below are historical. Accounting drafts
continue posting only on Central; stock and cashier ownership remain unchanged.

# Branch model gateway

Central is dev-migrate19. Apply this addon to branch19 only.

Install this branch-only addon with ab_branch_sync, ab_odoo_connect and
ab_odoo_replication. It extends the existing retry job; it adds no cron job.

Configure the connection only in Settings > Technical > Parameters > System
Parameters. Inventory, model requests and replication all read the same keys:

- ab_central_branch_connection.url: Central URL
- ab_central_branch_connection.database: Central database
- ab_central_branch_connection.api_key: encrypted branch API key
- server_gateway: True to enable model gateway mode
- ab_branch_gateway.capture: True to queue permitted model changes

Configure decryption_key in the server configuration first. New shared API key
values are encrypted when saved. Select the shared api_key parameter and choose
Action > Encrypt API Keys to encrypt an existing plaintext value. Repeated
execution preserves valid ciphertext. Only system administrators can encrypt.

Use Branch Synchronization > Operations > Connect to Central to refresh model
policies and perform existing inventory enrollment. Model failures show a warning;
legacy stock keeps its existing availability restrictions. There is no gateway
tab in Settings. Policy caches and inventory readiness are system-managed.

Before switching from the old gateway configuration, compare the existing
inventory values with server_address, server_db and server_api_key. Reconcile
conflicts explicitly, without publishing keys. Old records are preserved but are
not read as fallbacks. Keep the same effective URL/database to resume pending
requests; destination changes remain blocked. Never change database.uuid for setup.

Use the standard Central-issued API key already used by inventory. The same key
may be copied to all branches; no branch generates a key. There is no per-branch
key setup in Central or its Branches form. Each request sends the branch's
configured db_serial in X-Branch-Replica and its existing database UUID as origin.
Central verifies the shared key, resolves the existing replica and applies its
store/company scope. It automatically retains the serial/UUID association for
request identity; changing an established serial or UUID is rejected.

Model and field permissions are configured once in Central Shared API Models.
Assigned Records are also configured on that shared policy. Standard Central
key rotation, expiry and revocation apply to inventory, models and replication.
Inventory Writer API keys cannot bypass the gateway through ordinary business
RPC. Normal interactive password sessions are unchanged.

Set ab_branch_gateway.capture to True after reviewing the initial Central policies. Doctors
and Customers start Read & Write. Local changes queue in the same transaction
as the business change. Delivery starts after commit and resumes through the
existing minute retry job. The Doctors POS action returns a queued request
reference while Central processing is pending.

Open Branch Model Requests to inspect failures and retry explicitly. Requests
are immutable. Authentication and validation failures stop automatic delivery;
network failures retain the same identity. Never create another request to
resolve an uncertain outcome. Check the existing request first.

Requests and payloads are retained in the Branch database. Delivery does not
create or read per-request files. Requests cannot be replayed to another
URL/database after a connection change. Include the database journal in backups.
Acknowledgment runs only after local application commits.

Central values, including computed fields, are stored in snapshots. Models
marked Need Replication are downloaded through JSON-2. Available Doctors,
Customers and matching master records are updated through ORM; snapshots remain
available when a computation module is absent. Stock quantities use the existing
inventory snapshot workflow. Pending local edits are protected from older
Central snapshots.

Snapshot identities include the Central destination, model and Central record.
Repeated downloads update the same snapshot. Cost centers match existing local
records by code, and employees by accid; these identifiers must be unique and
populated. Missing business addons retain values in snapshots. They are not
installed automatically. Captured related records use a code or name reference,
which Central resolves within its permitted scope. A change of Central
destination cannot reuse the previous destination's record IDs.

Accounting remains Read Only by default. To enable journal submission, review
both header and line policies, writable fields, account/document-type scopes,
and the shared user's existing accounting authorization. Administrators can use
Send Journal to Central from a draft journal's Action menu. Central creates the
header and lines and invokes its normal posting validation in one transaction.
Related records use stable codes or names rather than assuming matching IDs.
Repeated submission opens the original request. Central posting status stays
in the gateway request; the branch draft is not posted a second time.

See ab_central_sync/API_SETUP.md for Central setup and verification gates.

Native POS Customer creation validates the user store, input and shared write
policy before the service creates and queues the Customer. The validated contact
number also populates the work phone required by Central. Backend Customer
access remains read only.

The actual local cycle on abdin_replica_branch19 and restoreDb passed on
2026-12-02. It includes Doctor/Customer capture, live purchase receipt, fractional
sale, Branch collection/refund, supplier credit and separate Central journal
posting. LOCAL261202P in store 176 closes at 11 boxes. Protocol 3 retains cash
records on Branch and mirrors payment statuses on Central. The local Customer
policy scopes rows through default_store_id.

Existing retry job 105 runs every minute. Existing stock snapshot job 106 runs
hourly. Existing model job 107 calls
model.run_replication_schema() every five minutes; duplicate Doctor-only job 108
is disabled. Automatic scheduling with one cron thread and the Branch19 reload
were explicitly approved and verified by downloading a Central-only Doctor.
Use the corresponding Central ab_central_sync/API_CYCLE.md local-cycle section
for record IDs, permissions and detailed manual retest steps. Private database
backups and verification outputs are in /tmp/local-api-cycle-20261202.
