1875684c3 | erp19 | 2026-12-28 | ab_sales_cashier/ FIX queue job receive

- Acknowledge stock movements whose document or batch is pending review.

Files changed:
- `ab_sales/models/record_sync.py`

Current changes before commit:

- Post verified Branch stock on Central while invoice or return reporting is pending. Link the original movements to the reporting line once it arrives.
- Reapply stock reviews using the original movement identity, retain the original review evidence, and record the matching Central movement on completion.

Files changed:
- `ab_sales/models/record_sync.py`
- `ab_sales/models/receiver.py`
- `ab_sales/changelog.d/2026-12-31-branch-stock-posting.md`
