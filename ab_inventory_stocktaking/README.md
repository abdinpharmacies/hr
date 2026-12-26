# Branch Inventory Stocktaking

This is the Branch variant. Install it from `branch19`; the Central variant is
maintained separately on `dev-migrate19`. Install Central first. Use the existing
queue runner; this module adds no cron or additional runner.

Open **Stocktaking → Counting Workspace**, select an enrolled store, and create a
session. A session holds multiple documents. Search by barcode, product code or
name, select a price/expiry group, or preload expected groups for a store count.
The committee selects groups, never individual batches. A repeated scan focuses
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

The **Stocktaking Committee** role can count only assigned Inventory Stores in
its allowed companies. The **Stocktaking Save to Store** role implies committee
access and permits posting and delivery retries. Settings administrators retain
access within their active companies. All workflow permissions are enforced by
the server; users do not receive direct ledger editing rights.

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
