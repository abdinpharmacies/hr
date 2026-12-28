# Branch Inventory Stocktaking

This is the Branch variant. Install it from `branch19`; the Central variant is
maintained separately on `dev-migrate19`. Install Central first. Use the existing
queue runner; this module adds no cron or additional runner.

Open **Stocktaking → Counting Workspace**, select an enrolled store, and create a
session. A session holds multiple documents. Search by barcode, product code or
name, select a price/expiry group, or preload expected groups for a store count.
The stocktaking officer selects groups, never individual batches. A repeated scan focuses
the existing row and preserves its count.

Prices and counts use the batch's recorded reference unit. The screen labels it
**Reference Units** because the recorded Sales conversion is authoritative; the
current product's box or selling unit can change. Different recorded prices and
expiry dates form separate groups. No expiry is a distinct group. Blank means
**Not Counted**; enter `0` explicitly for zero stock.

- **Save Draft** persists editable counts without inventory movements or jobs.
- **Mark Ready** fixes the proposed batch allocations without posting. Later
  documents project earlier ready documents in that session.
- **Save to Store** posts locally and queues delivery in the same transaction.
  It does not contact Central. Save earlier ready documents first.
- **Save All to Store** posts ready documents in session order. A conflict rolls
  back the complete set, including its inventory movements and delivery jobs.
- **Reopen for Recount** archives a ready document's proposed allocations and
  clears its counts. Reopen dependent ready documents first.
- **Correct Document** creates a linked document. Posted history is never edited
  or deleted.

Enter the total physically present. With expected batches `12 + 8 + 5`, counting
`5` deducts `12` then `8`. A later total count of `25` restores those same batches.
Partial recoveries leave the rest outstanding. Shortages use the oldest verified
receipt first, with its movement ID as a stable tie breaker. Recoveries consume
the oldest outstanding shortages. Excess overage goes to the newest verified
eligible batch in the same group; missing evidence requires review. Expired
batches and batches with pending holds cannot be adjusted through this screen.

The **Stocktaking Officer** role sees every active store across all companies,
without personal Inventory Stores/company assignments or active-company filtering.
The existing screen detects whether the selected store belongs to this Branch.
Local stores use the native workflow. Other stores load their real sessions,
documents and verified batch groups from their owning Branch through Central.
Every document ID is used only on its owning database; there is no local fallback
for a remote ID. The screen keeps its existing store/session controls and actions.

Stocktaking Officer is the only operational stocktaking role. The former
Committee group is removed on upgrade; existing Save-to-Store users keep their
role under the new name. Former committee-only users need an administrator to
assign the Officer role. Settings administrators without it retain their
active-company scope. Permissions are enforced server-side.

Use the existing encrypted `ab_sales.central_url`, `ab_sales.central_db` and
`ab_sales.central_api_key` connection and its enrolled replica. Shared store,
company and product IDs must match Central; local batches must have verified
Central batch references and recorded conversions. The original delivery body
and destination are retained. Recoveries wait for the shortage acknowledgment.
**Queued**, **Synced** and **Needs Attention** describe delivery. A failed delivery
does not undo local stock. **Retry Delivery** reuses the original identity.

The runner uses the module-owned `root.stocktaking` channel. Delivery retries are
bounded to 20 attempts, with delays defined in the queue function. Exhausted or
rejected delivery needs review. Central's **Reconciled** state is a separate
review and never applies a second adjustment.

Keyboard shortcuts follow the copied Transfer window: `F2` search, `F9`/`F12`
barcode, arrow keys select a group, `Enter` searches/selects, and `F8` focuses a
count. Posting requires the explicit action buttons. Layout, sidebar, resizing,
minimize, maximize and fullscreen controls are module-scoped copies.

Both Arabic language codes are included. See `VALIDATION.md` for local evidence
and the rollout checks still required before a live pilot.

## Remote counting and saving from the same screen

Install the matching Central gateway version first, then this Branch version on
the source and every receiving Branch. No extra fields are added to the counting
screen. The new `ab_stocktaking_remote_operation` table is an internal audit and
delivery ledger, not a second stock ledger.

For a remote store, the source persists the original request and existing
queue_job job in one transaction before attempting delivery. Central resolves
exactly one active enrolled owner and forwards an allowlisted JSON-2 action over
HTTPS. The receiver validates its configured service user, Central UUID, its own
database UUID/serial, and the exact store ID/code/company. Store references must
match across replicas; mismatches fail instead of searching by name or code.
The target serializes the operation with its native store lock and commits the
incoming identity/result together with the normal stocktaking workflow. The
source creates no inventory movements for remote stores. The target's existing
delivery job subsequently mirrors its signed movements on Central as usual.

Both Save to Store and Save All to Store run on the owner. Document/session
revisions reject stale requests, and native count-baseline checks still apply.
Immediate and deferred shortage/recovery allocations remain native. The original
human requester is retained by source UUID/serial and actor ID/name; target
posted_by records the executing service user. Incoming operation.document_id
links the target draft/posting to that origin audit. Central reconciliation
remains a separate review and cannot post stock again.

A lost HTTP reply does not prove failure. The source keeps the same UUID, locks
edits for that pending request, and restores it from its server ledger even if
browser storage is cleared. A confirmed target rejection is recorded atomically;
HTTP/authentication failures alone remain uncertain. Completed results stay
recoverable until the requester acknowledges them. Store switching can continue
without abandoning a different store's request. Automatic attempts are bounded
to 20 on root.stocktaking; explicit recovery reuses the original identity.
No cron, hooks or extra runner are added. Do not change a pending request's
destination; restore the original connection and recover that identity first.

### Connection setup

1. On Central, the source Branch's existing Inventory Writer API account needs
   **Stocktaking Gateway**, in addition to its existing Sales Stock API posting
   role/enrollment. Human stocktaking users only need **Stocktaking Officer** on
   the source instance. They do not receive integration credentials.
2. On each receiving Branch, create a dedicated non-root internal API account
   using normal Odoo administration and assign **Remote Stocktaking Service**.
   This technical role implies Stocktaking Officer. Issue its API key through
   Odoo's supported API-key administration.
3. A Settings administrator calls
   `ab_stocktaking_remote_operation.configure_receiver(user_id, gateway_uuid)`
   on the receiving Branch. Use the actual selected service-user ID and Central's
   existing database.uuid; never change database.uuid to enroll anything.
4. Configure the destination on Central as documented in its README, using the
   receiving Branch's confirmed HTTPS URL, database and existing database UUID.
   Keys stay encrypted in system parameters, never in repository files.
5. Keep the source's existing ab_sales Central connection enrolled, and the
   receiving Branch's normal stocktaking delivery connection working. Its
   Central writer must have the appropriate company scope for its own stores.
   Confirm unique store ownership and shared record-ID parity before enabling.

Remote reads/count edits require the destination connection. If a mutation was
already queued, it can finish through the existing runner when connections
return. This does not claim offline access to a Branch that was never reached.
HTTPS certificates must validate on all participating servers; TLS verification
and redirects are not bypassed. Use the technical Operations model under normal
administrator tooling to inspect queued/rejected/attention records by UUID.
Keep history; direct operation/state edits and unlink are blocked.
