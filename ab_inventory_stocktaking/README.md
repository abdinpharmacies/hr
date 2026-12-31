# Branch Inventory Stocktaking

This is the Branch variant. Install it from `branch19`; the Central variant is
maintained separately on `dev-migrate19`. Install Central first. Use the existing
queue runner; this module adds no cron or additional runner.

The workspace follows the POS layout: document cards in the side rail, store
and session context above, counting totals and save actions beside it, product
search cards on one side and counted lines on the other. Product results stay empty until a nonblank search is entered and clear again
when it is removed. Inline price, product type and in-stock controls share the
existing local Advanced Search filters; they do not populate an empty query.
Click a line to focus Counted; press Enter from Counted to return to search.
Large counting documents display 100 lines per page with Previous/Next controls.
Barcode selection and count validation move to the page containing the focused
line. Progress, Save Draft and posting still cover the complete document;
pagination never drops local lines or limits the submitted counts.
Cards show Current from the selected group's projected Expected at the top,
with the cached POS aggregate below. The aggregate is read at opening under the
existing POS permissions and normalized for display; it never changes a count or
stock proof. Missing or denied cache values remain unavailable. Refresh recalculates
from the opening data, and the yellow Report opens a read-only report of loaded
stocktaking snapshots. Both actions stay local, including for barcode-only items.
Counted sits directly before Expected; price-option pills are headed Batch Group.
The document cloud remains inside its card. Smaller windows stack the panels;
the count table keeps its own horizontal scroll rather than squeezing quantities.

Open **Stocktaking → Counting Workspace**, select an enrolled store, and create a
session. A session holds multiple documents. Search by barcode, product code or
name, select a price/expiry group, or preload expected groups for a store count.
The stocktaking officer selects groups, never individual batches. A repeated scan focuses
the existing row and preserves its count.

In Barcode mode (F9), a completed unique barcode adds the item and focuses
Counted automatically; shared barcodes or multiple stock groups remain selectable.
Opening snapshots include a compact, permission-filtered local barcode directory
for active products absent from the store's verified groups. These items can be
counted and saved in IndexedDB as Draft for review. Their price, expiry and UoM
remain unresolved; database upload and stock posting require a verified eligible
batch. No batch is invented from the product master. Groups already flagged for
stock review do not receive a zero-balance catalog fallback.

The UoM column uses the batch's recorded `ab_product_source.uom_sales_id`.
Price, Expected, Counted and Short/Over are displayed in that unit; inputs are
converted to reference units for native allocation and posting. The current
product default unit is not substituted. Missing, invalid or mixed batch sales
units retain the explicit Reference Units representation. Different recorded
prices and expiry dates form separate groups. No expiry is a distinct group.
Blank means **Not Counted**; enter `0` explicitly for zero stock.

At opening, native Branch stores read only the authorized directory, owner/store
identity, product-filter metadata and pending-request recovery. Existing browser
sessions, documents and stock caches remain in IndexedDB. Other stores initialize
only when selected; there is no background full-store download. The server
advertises `browser_lazy` so a browser using newer assets can keep the previous
snapshot path until the running Python service has been reloaded.

Typing searches at most 24 candidate products per request, prioritizes an exact
code and prepares verified price/expiry groups only for those product IDs.
Shortage history remains included for the requested products, including exhausted
recoverable groups. Additional POS display totals load after the results, without
blocking them. Clearing the query makes no catalog request. Failed connections
search previously loaded data and show that limitation; authorization/business
errors are not treated as offline responses. Barcode auto-selection requires a
complete cached lookup or a full prepared catalog. Partial offline matches stay
explicit choices rather than guessing a product.

**Preload Expected Groups** explicitly reads the full snapshot and adds its
eligible groups to the current local document. It can take longer and prepares
broad offline coverage. Ordinary offline search/counting covers only previously
loaded products. A remote store retains its existing authenticated owner snapshot
route when first selected; the new native read APIs do not alter the Central
protocol or silently use source-local IDs for another Branch. Held or unverifiable
groups remain visible for review and cannot be prepared for posting.

- Each count edit is saved in this browser's IndexedDB. Blank and explicit zero
  remain distinct. Browser storage is isolated by database identity, user and
  store, and the snapshot is bound to the actual owning database/company/store.
- The **sidebar** uses the POS slot layout for the selected counting session:
  ten numbered cards per page, Empty/Ready/Used counters, create-or-restore choices
  and integrated cloud upload. More pages keep larger sessions available. Slot
  positions persist in IndexedDB and never change document chronology or appear
  in owner posting payloads. Ready still means a prepared stocktaking count;
  Used counts the other occupied slots on the visible page, including Posted.
- **Remove / Delete All Drafts** discard eligible browser-only proposals in the
  current session after confirmation. Uploaded/posted records, conflicts and
  unresolved submissions remain protected. A local Ready proposal is kept when
  later retained counts use its stock groups; unrelated groups remain independent.
  Bulk removal can discard a whole local dependency chain together. Confirmations
  retain their original store/session and document set; no server delete RPC is
  sent. Restoring opens the existing document in its owning session.
- **Documents** opens a list-and-details section for the selected store. Browser
  drafts are available immediately. Native server documents load as 20-header
  pages; searching by document/session/product/code and state uses the server
  without downloading every document's count lines. Selecting a server card
  loads its detail and required Ready predecessors from that session, preserving
  deferred projection and Save All ordering. Detail rows render in batches of
  100 with **Load More**. Visited headers/details remain cached for outages.
  **Refresh from server** refreshes recovery metadata and document headers without
  reloading all stock. Modified drafts and uncertain-delivery locks remain intact.
  This does not provide offline cold-start access to an unavailable Odoo web
  client or an owner never contacted.
- **Save Draft** durably saves and prepares the complete local document. It
  replaces **Mark Ready** in the workspace. It sends no RPC, creates no database
  draft/allocation/job, and never moves stock. Later local documents project the
  earlier prepared counts. Partial editing remains cached without this button.
- The **cloud upload on each sidebar document card** optionally uploads that
  document to its owner's database without posting stock. Partial drafts remain
  editable database drafts; prepared drafts use native Ready validation and
  allocations. Upload earlier local documents first to preserve native ordering.
  Local-only drafts live in this browser; use the card upload for a database copy.
- **Save to Store** submits the selected prepared document to its owner. The
  server rechecks the snapshot, scope, session/document revisions, projected
  expected counts and exact native batch allocations before posting and queuing
  delivery in one transaction. It does not synchronously push stock to Central.
- **Save All to Store** submits prepared documents in session order. Any native
  conflict or queue failure rolls back the entire business action and movements.
- Upload and Save-to-Store requests validate only their submitted products and
  price/expiry groups, retaining the related batch evidence, shortage history and
  session-order checks. Their durable acknowledgment contains only the submitted
  documents and refreshed groups, not a full-store stock/barcode download or
  aggregate display totals. The browser merges this partial response without
  discarding other cached products, price groups, documents or local edits.
  Existing stored receipts keep their original response on replay. Full-store
  loading remains an explicit **Preload Expected Groups** action.
- **Reopen for Recount** is local and clears prepared counts. Reopen dependent
  ready documents first. The row's **Recount** refreshes only that explicit
  product ID from the native server before replacing its baseline and clearing
  its count. During an outage it can use an existing cached group; the server
  still verifies stock/revisions before posting. Posted history remains immutable.
- **Correct Document** creates a local correction linked to the explicit posted
  owner document. No database record is created until upload or Save to Store.

The percentage becomes a one-shot check after a successful local Save Draft.
IndexedDB errors block further edits; retry a failed local save from the message.
A conflicting tab must reopen instead of overwriting a newer cached version.
The Prices column remains descriptive POS batch-group data, distinct from the
batch sales-unit presentation of Price/Expected used for stocktaking.

Before explicit upload/post the immutable request and its identity are saved in
IndexedDB. Unknown delivery keeps that store locked to the original request.
Use **Retry original submission** for the same body. Completed local submissions
also retain an owner-side receipt until the browser has persisted the result and
acknowledged it; a cleared browser cache can recover that receipt at opening.
A confirmed business rejection preserves the local counts and a durable rejected
receipt, with no partial native documents or movements. An HTTP/auth/transport
failure alone does not unlock an uncertain request.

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
does not undo local stock. Delivery recovery uses the existing queue and native
retry workflow with its original identity.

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

Opening a remote store uses the read-only `browser_snapshot` contract. These
reads create no operation record or native ledger revision. Only an explicit card
upload or Save-to-Store action starts a write. For that write, the source persists
the original request and existing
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
