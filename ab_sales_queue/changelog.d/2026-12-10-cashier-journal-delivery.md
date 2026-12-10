Current changes before commit:

- Queue delivery directly when cashier journal entries post, retaining the existing Central payload and destination checks.
- Ignore queued cashier work whose entry no longer exists or whose reference does not match the job, so a database reset cannot replay a receipt through a reused record ID.

Files changed:

- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-10-cashier-journal-delivery.md
- ab_sales_queue/models/cashier_delivery.py

Branch deployment: 19.0.1.0.5 is installed and the queue runner is active. Both jobs left over from the operator's earlier journal reset stopped retrying because the original entry was gone. Verified Central's old journal read-only; did not submit or resend any cashier entry.

2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

- Tracked sale documents, inventory movements, and cashier entries in separate delivery workflows.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-09-stock-movement-origin.md
- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/models/stock_delivery.py
