# Sales Queue (Branch only)

`ab_sales_queue` adds the Queue Job workers to Branch. The core Sales and
Cashier modules can load without `queue_job`; Central does not install this addon.

1. On Central, deploy and upgrade `ab_sales_cashier` to the journal receiver
   version. The existing enrolled sales and handover transport user is used.
2. On Branch, upgrade `ab_sales` and `ab_sales_cashier` before reinstalling
   `queue_job`. Verify `ab_sales` no longer has a registered dependency on it.
   Review other addons that depend on `queue_job` before removing it.
3. After `queue_job` is ready, add it to the existing `server_wide_modules`
   setting, keep Odoo HTTP workers enabled, and install `ab_sales_queue`.
   Use the Queue Job runner's existing channel configuration (default `root`).
4. On an upgraded Branch, activate the existing **Deliver branch sales reports**
   scheduled action and set it to **1 hour**. Its initial XML record is marked
   `noupdate`, so an upgrade will not change an existing schedule. Queue jobs
   take priority; the hourly pass delivers due committed events directly even
   if the job runner is unavailable.
5. Use **Sync Pending Records** on the current Branch Replica form as a
   system administrator. It invokes the same delivery methods directly, even
   if the queue runner is down. Use it to recover previously parked sales,
   returns, or stock movements after resolving their original failure.
   Retained pre-cutover records are not automatically replayed.

Queued sales, returns, and sales/return stock movements retry without a limit
on any delivery failure, including Central rejections. They try again after 60
seconds (10 seconds for a record lock). New failures stay queued in the hourly
fallback as well. Records already marked **Attention** are not automatically
replayed; older blocked stock movements must be recovered before later ones.

Sales, returns, saved sales/return movements, and posted cashier journals
use the same `sync_state` vocabulary. Workers read committed records rather
than saved payload copies. Inventory uses the original Branch movement ID as
`res_id` with the authenticated `db_serial`. Purchase and transfer approvals
remain on their current delivery paths.

A cashier payment/refund waits for its Central sale or return, not for a
stock-side settlement event. For a handover, the worker sends its journal and
close report using their original identities and marks the header received
only after both are acknowledged. Close review remains a business outcome.
On Central, inspect **Cashier Close Reports** to distinguish
transport acknowledgement from reconciliation or review.

Backfill keeps the original entry, line, document, and close references.
Review failed jobs for missing accounts, employees, or history before retrying.
Do not generate replacement bills or journal entries to fill a gap. Verify
per-store, per-account totals and the last contiguous journal serial on Central.

## Branch record identity and metadata

Upgrade Central Sales and Cashier before deploying this version on Branch.
Sale stock events continue to carry the Branch header ID in `document` and
each line ID in `line`. Cashier journal snapshots send a `res_id` for the header
and each line. In both cases the queue sends one document with nested lines;
Central sets the Central `header_id` on receipt. The authenticated connection
provides the Branch database serial.

New payloads can carry `json_metadata` separately for their header and lines.
Explicit exports avoid sending unrelated local fields or credentials. The
queue keeps existing snapshots byte-for-byte on retry and does not replay
already-received sales to add metadata retroactively.
