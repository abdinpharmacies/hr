0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Introduced central stock synchronization and replica enrollment.

Current changes before commit:

- Return the authorized store’s pending count for the POS badge and include it with receipt pages. Badge-only requests read invoice headers.

- Serve one live pending receipt per request for the authorized store. Validate the reviewed revision and post a physical delivery once.

- Activate native inventory per enrolled store, preserve the legacy movement quantity and serve verified batches and package factors. Bind purchase receipt access to the enrolled API user.

- Use the purchase invoice’s recorded product unit when validating receipts and batch conversions.

Files changed:

- ab_central_sync/controllers/main.py
- ab_central_sync/models/__init__.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/sales.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/replication.py
- ab_central_sync/security/ir.model.access.csv
- ab_central_sync/views/enrollment.xml
- ab_central_sync/workflow.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/changelog.d/2026-11-29-store-ledger.md
