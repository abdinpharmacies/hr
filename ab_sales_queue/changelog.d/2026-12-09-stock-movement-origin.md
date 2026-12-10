928f9a65 | emadco88 | 2026-12-08 | ab_sales_queue/ UPD send Branch journal IDs and preserve metadata in queued payloads

Current changes before commit:

- Build cashier payloads from committed journal records and track their delivery through the common sync state.
- Acknowledge both handover requests before marking the journal synced. Admin and hourly recovery reuse the same delivery path.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-09-stock-movement-origin.md
- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/models/stock_delivery.py
