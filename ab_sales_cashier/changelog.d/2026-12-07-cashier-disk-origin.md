## Current changes before commit:

- Send cashier entries under the Sales connection's journal identity. Keep
  existing UUID-origin entries intact and distinguish disk-bound replicas that
  share a disk serial.

Files changed:

- `ab_sales_cashier/models/journal_workflow.py`
- `ab_sales_cashier/changelog.d/2026-12-07-cashier-disk-origin.md`
