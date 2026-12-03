496fb97195b3bef5d891538f9848332b3436cf5d | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Serve store-specific stock and reviewed purchase receipts from central.
- Support native inventory activation for an enrolled store.

Files changed:

- ab_central_sync/models/store_ledger.py
- ab_central_sync/controllers/main.py
- ab_central_sync/models/operation.py
- ab_central_sync/workflow.md

Current changes before commit:

- Complete an explicitly converted pending purchase movement during physical receipt, preserving its identity, source and physical quantity.
- Reject changed quantities, sources and native units; reuse the saved movement on repeated posting.
- Document converted pending receipt handling and the required central Python reload.
- Increment the central module version to 19.0.5.1.1.
- Reuse the existing validation message and its Arabic translations in both catalogs; no user-facing source strings were added.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-01-converted-pending-receipts.md
