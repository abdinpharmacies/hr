# Central Inventory Stocktaking

This is the Central variant. Install it from `dev-migrate19`; the Branch variant
is maintained separately on `branch19`. Install Central before enabling Branch.

The enrolled Branch connection submits committed stocktaking documents to the
Odoo JSON-2 method `ab_stocktaking_document.receive_document`. The receiver uses
the existing Sales API writer role and replica enrollment to validate origin,
store, company and batch references. It mirrors the submitted signed movements
once, with their original movement IDs. Retries must keep the original document
identity and body. A recovery waits for its original shortage document.

In **Stocktaking → Documents**, reviewers can inspect group counts, signed batch
allocations, original shortages, corrections and the mirrored inventory entries.
**Reconcile** records the reviewer and time; it creates no inventory movement.
The connection account cannot reconcile, even if it also has a reviewer role.

Assign the **Central Stocktaking Reconciler** role through normal Odoo user
administration. Reviewers can read and reconcile stocktaking documents, count
lines and allocations across every store and company, including companies not
assigned to the user or active in the company selector. No per-user store or
company assignment is required for stocktaking review. This permission does not
grant access to other companies' operational records or permit inventory edits.
Settings administrators without the reviewer role retain their active-company
scope. Branch delivery authentication and enrolled store/company checks remain
unchanged; non-administrator delivery accounts cannot reconcile.

Counts use the batch's recorded reference unit, price and expiry. They do not use
the current catalog price. Missing receipt evidence, changed identities,
overdrawn batches, outstanding holds and invalid recovery links are rejected for
review. Posted documents, allocations and stocktaking movements are immutable.

English source strings and both `ar` and `ar_001` catalogs are included. Local
validation results and remaining rollout checks are recorded in `VALIDATION.md`.

## Remote stocktaking gateway

This variant also provides an allowlisted JSON-2 gateway for the unchanged
Branch counting screen. It does not calculate allocations or post stock on
behalf of another Branch. It authenticates the source using the existing
Inventory Writer enrollment plus **Stocktaking Gateway**, resolves exactly one
active owner for the selected store, and forwards the original identity/action
to that Branch's configured HTTPS receiver. Shared IDs are used directly;
store ID/code/company mismatches and ambiguous ownership are rejected.

### Configuration

Install this version first, then update the source and receiving Branch variants.
The source API account needs Stocktaking Gateway and its existing Sales Stock
API posting role, with its original replica/origin enrollment. Gateway access
does not grant reconciliation. Receiving Branch service accounts are separate
and use Remote Stocktaking Service; see the Branch README for receiver setup.

A Settings administrator configures each destination through
`ab_stocktaking_document.configure_remote_branch(serial, url, database, key, database_uuid)`.
Use the confirmed receiving Branch serial, HTTPS base URL, actual database,
that Branch's issued service API key, and its existing database.uuid. The method
validates the target enrollment and encrypts the key using decryption_key from
the Central server configuration. It stores module-owned remote.<serial>.*
system parameters under ab_inventory_stocktaking, not credentials in source.
Never change database.uuid to configure this connection. Set the receiving
Branch's gateway UUID to this Central database's existing UUID.

The exact destination UUID/serial, store ID/code/company and a route fingerprint
are bound to every request. Changing a destination blocks an unresolved request
instead of sending it elsewhere. Keys are only decrypted for the fixed JSON-2
receiver; redirects and TLS verification bypasses are not supported. No generic
model/method proxy or per-user store/company assignment is added.

The gateway stores no separate inventory or operation table and adds no cron or
runner. The Branch operation ledger is authoritative for request results. A lost
reply or HTTP/auth error remains pending; only the target's recorded rejection
proves rollback. Successful retries return the original target result. The
target's normal stocktaking queue mirrors signed movements through receive_document,
and Reconcile remains a separate final review.
