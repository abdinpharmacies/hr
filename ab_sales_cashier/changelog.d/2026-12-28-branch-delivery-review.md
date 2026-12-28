a474b6b39 | demo-erp19 | 2026-12-25 | ab_sales_cashier: receive cashier entries by shared account ID

- Enabled validated reporting of cashier accounts using shared IDs.

Files changed:
- `ab_sales_cashier/models/journal_mirror.py`

Current changes before commit:

- Acknowledge cashier delivery with review evidence when Central cannot link the settlement or reconcile the handover. Preserve the existing journal and settlement posting checks.
- Use the same review payload on handover retries and let late cutoff entries trigger reconciliation.

Files changed:
- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/models/journal_mirror.py`
- `ab_sales_cashier/changelog.d/2026-12-28-branch-delivery-review.md`
