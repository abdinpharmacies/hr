576e09e8 | Hossam Elsheikh | 2026-12-08 | ab_sales/FEAT: send receipt rejections to Central and retain the approving employee

Current changes before commit:

- Add an optional Branch queue addon for the existing ordered stock replay, purchase receipt delivery, full cashier journals, and close reports.
- Recover work from posted Branch records after reinstalling Queue Job, with the original references on retry and backfill.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__init__.py
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-08-branch-queue.md
- ab_sales_queue/i18n/ar.po
- ab_sales_queue/i18n/ar_001.po
- ab_sales_queue/models/__init__.py
- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/models/stock_delivery.py
