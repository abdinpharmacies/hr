9b1f309e8 | emadco88 | 2026-12-25 | ab_sales_queue: send cashier account IDs in journals and handovers

- Send shared Odoo cashier account IDs in journals and handover declarations.

Files changed:
- `models/cashier_delivery.py`
- `changelog.d/2026-12-25-cashier-shared-account-ids.md`

cf5fddcde | emadco88 | 2026-12-15 | ab_sales_queue: retry Branch record delivery indefinitely

- Keep Branch sales and stock delivery eligible for retry when Central cannot accept it yet.

Files changed:
- `README.md`
- `__manifest__.py`
- `changelog.d/2026-12-15-record-delivery-retries.md`
- `models/stock_delivery.py`

Current changes before commit:
- Fail a cashier delivery job when Central rejects the entry, preserving the handover's Needs Attention state and exposing the rejection in the job.
- Preserve retries for temporary failures and require a matching Central acknowledgement before cashier, sales document, or purchase receipt delivery completes.
- Prevent manually marking these delivery jobs Done through the queue job interface.
- Translate the new delivery failure messages into Arabic.

Files changed:
- `changelog.d/2026-12-31-delivery-acknowledgement.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/cashier_delivery.py`
- `models/stock_delivery.py`
