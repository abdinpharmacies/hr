91616b54 | emadco88 | 2026-12-08 | ab_sales_queue/FEAT: queue Branch stock, cashier journals, and shift closes

Current changes before commit:

- Send native cashier journal and line IDs alongside existing retry references.
- Keep lines nested under their header and freeze optional reporting metadata only when new snapshots are built.

Files changed:

- ab_sales_queue/README.md
- ab_sales_queue/__manifest__.py
- ab_sales_queue/changelog.d/2026-12-08-branch-record-metadata.md
- ab_sales_queue/models/cashier_delivery.py
- ab_sales_queue/models/stock_delivery.py

Live verification (`abdin_replica19`): installed and ran the queue. Sale
`217104` and its settlement reached Central as receipts `80` and `81`, with
the original sale retried after correcting the worker's configuration.
The live cashier snapshot has journal `res_id=32`, nested line `res_id=30`
and metadata. The posted payment remains on Branch; journal job `941323`
received HTTP 403 from the existing Central transport permission check.
