8c4317a1 | demo-erp19 | 2026-12-08 | ab_purchase/ ab_sales/ UPD add reject purchase to make it pending_main again

- Return rejected purchases to main inventory and retain the rejection history.

Current changes before commit:

- Show Branch the lines released to its store, including individual lines resent after rejection. Return batch details only for those lines.
- Apply each decision to the reviewed lines. Keep the purchase pending until all lines are saved.
- Replay confirmed decisions by revision, including retries after subsequent releases.
- Send the invoice date with the receipt page without changing queued approval revisions.

Verified in isolated Odoo 19 databases. A five-line rejection followed by releases of one, two and two lines saved the purchase only after the final receipt. Stale decisions and out-of-scope requests left stock unchanged.

Files changed:

- ab_sales/models/receiver.py
- ab_sales/models/receipt_batches.py
- ab_sales/changelog.d/2026-12-14-partial-purchase-receipts.md
