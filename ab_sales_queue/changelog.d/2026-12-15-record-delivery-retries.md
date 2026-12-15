Current changes before commit:

- Retry queued Branch sales, returns, and their inventory deliveries indefinitely on any delivery failure, without changing the original document or movement identities.
- Keep newly rejected deliveries queued in the hourly fallback. Previously parked records still require explicit recovery. Cashier and purchase jobs are unchanged.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-15-record-delivery-retries.md
- ab_sales_queue/models/stock_delivery.py

Branch deployment: `19.0.1.0.6` upgraded on `proxmox-3` (`abdin_replica19`).
Retry checks passed for rejections, waiting responses, unexpected errors, and locks
after 1,000 attempts. Both Odoo services and the queue runner were healthy after
restart. No new delivery job ran during verification; no parked records were replayed.

2a1b411e | emadco88 | 2026-12-10 | Track Branch sales, stock, and cashier sync separately

- Tracked sale documents, stock movements, and cashier entries in separate delivery workflows.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-09-stock-movement-origin.md
- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/models/stock_delivery.py
