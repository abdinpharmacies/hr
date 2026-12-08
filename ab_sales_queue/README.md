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
4. From the active Branch replica, use **Sync Sales Reports** to rebuild jobs
   from committed bills, returns, purchase approvals, and cashier journals.
   Run this once at cutover and again if queue records are lost. It does not
   submit or post a new business transaction. Do not run the legacy periodic
   sales delivery cron as a second normal worker.

Stock workers keep each store's original replay order and tokens. A cashier
payment/refund waits for its stock-side settlement receipt on Central. Close
reports travel independently; Central can acknowledge them before their full
journals arrive. On Central, inspect **Cashier Close Reports** to distinguish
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
