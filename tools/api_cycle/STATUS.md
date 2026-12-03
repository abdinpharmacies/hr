# Current activation — 2026-12-03

Separate Model API: /ab_central_sync/v4/models/<action>, with existing v4/JSON-2
aliases retained for request compatibility. Central ab_central_sync 19.0.8.1.0;
Branch ab_branch_gateway 19.0.3.1.0 and ab_odoo_connect 19.0.2.3.0. Inventory runtime
fingerprints remain unchanged. Current setup, flow and recovery documentation is
ab_central_sync/API_SETUP.md. The earlier entries below are historical.

# API cycle implementation status — 2026-12-02

## Current authentication

Inventory, model requests and replication use the same standard Odoo API key
issued on Central. One Central Inventory Writer key may be copied to all
branches. Branches do not generate keys. There is no per-branch key configuration,
Branch API Keys screen or Connection Keys section in Branches.

Branches send their configured db_serial through X-Branch-Replica, their existing
database UUID as origin, the Central database through X-Odoo-Database and the
shared Central key through Authorization. Central resolves the existing active
replica and intersects its stores with the API user's Inventory Stores and
allowed companies. Native ledger origins must match the installation.

Central automatically retains the serial/UUID association for request identity
and recovery. This internal journal stores no key, fingerprint or per-branch key
expiration. Known serial/UUID pairs cannot be interchanged. Standard Central key
rotation preserves installation identities and pending requests. Key expiry or
revocation denies access; archiving one replica stops that branch independently.

Shared API Models defines model permissions, fields, Need Replication and
Assigned Records once for all branches. Read Only and Read & Write policies
remain separate from branch/company row scope. Generic deletion and direct stock
quantity writes remain unavailable. Inventory Writer API keys cannot bypass the
controlled endpoints through ordinary JSON-2, JSON-RPC, XML-RPC or API-key login.
Interactive password sessions are unchanged.

## Source ownership and activation

Migrate19 owns ab_central_sync 19.0.7.0.1. Branch19 owns ab_branch_gateway
19.0.2.1.1, ab_odoo_connect 19.0.2.2.0 and its existing branch/replication addons.
No branch runtime source or overlay is stored in Migrate19. Release packages copy
each role directly from its owning worktree.

Reload the intended Central Python process and upgrade ab_central_sync first.
Reload Branch19 and upgrade ab_odoo_connect and ab_branch_gateway; retain the
installed replication and inventory dependencies. Configure the existing shared
URL/database/Central key, server_gateway and ab_branch_gateway.capture on the
branch. Encrypt the shared key using the configured decryption_key. Connect to
Central refreshes model policies and performs inventory enrollment. Preserve
existing database UUIDs and pending journals.

The earlier isolated checks were followed by an explicitly requested local run
on restoreDb and abdin_replica_branch19. Their current modules, encrypted shared
key, policies and real HTTP/business cycle were verified. Native POS Customer
creation was repaired in Branch gateway 19.0.2.1.1. Existing retry/model/stock snapshot jobs were
verified, the model job follows policy selection, and one cron thread plus the
Branch19 reload were explicitly approved. Database backups, tagged record IDs
and private stage outputs are in /tmp/local-api-cycle-20261202. The detailed local
results, permissions and repeatable manual steps are in
ab_central_sync/API_CYCLE.md. The real shared key was reused, not rotated.

## Verification

Disposable codex_api_ databases and alternate ports were used. Checks cover:

- One standard Central key connects two different branch serials with no manual
  installation/key-binding setup. All key-setup UI and key fields are absent.
- Established serial/UUID mismatches, missing serials, inactive branches,
  expired/revoked keys and direct RPC bypass attempts are rejected.
- Shared policies, forbidden-field masking/search rejection, company/branch row
  scope, global Assigned Records and validated related references.
- Four concurrent submissions apply one business effect. Status recovery,
  immutable payloads, replay and repeated acknowledgment remain consistent.
- Offline delivery retains the outbox and credential-free JSON files. Local
  snapshot application commits before acknowledgment. Missing files regenerate.
- Central key rotation preserves a pending request and does not repeat its
  business effect. Destination changes cannot reuse old Central record IDs.
- Snapshot-only models preserve computed values without extra business addons;
  cost centers and employees resolve stable codes instead of database IDs.
- Accounting posts through approved Central actions. Repeated send reuses the
  request; invalid and nonfinite journals leave no partial accounting records.
- A synthetic opening, purchase/bonus receipt, fractional sale, cashier payment,
  customer return/refund and supplier credit reconcile to 11 closing boxes.
  Duplicate actions do not repeat effects; another store is untouched. Missing
  accounting authorization rolls back the whole purchase. Fixtures roll back.
- XML developer-mode upgrades, Python/XML syntax, both Arabic catalogs and
  runtime Arabic labels. Temporary HTTP/gevent ports are released.

## Remaining rollout gates

1. Apply targeted upgrades to the intended databases, configure the shared
   Central key and policies, and verify each replica/store assignment.
2. Review real product/package/UOM mappings before legacy stock cutover. This
   release does not convert a production catalog, stock or valuation baseline.
3. Accept complete sales, returns, receipts, reservations, valuation, contracts,
   promotions/reports and customer relationships on representative site data.
   The gateway does not replace required business adapters or data mappings.
4. Enable accounting writes only after reviewing header/line policies, shared
   account/document-type records and the Central user's accounting authorization.
5. Employee fingerprints and attendance remain deferred by user instruction.

Back up database journals, recovery files and the encryption configuration key.
Do not discard pending revisions to force completion. Use the retained
verification scripts described in README.md to reproduce the isolated checks.
