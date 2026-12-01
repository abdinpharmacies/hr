# ab_central_sync

496fb971 | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Maintained central synchronization and store inventory.

Files changed:

- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md

Current changes before commit:

- Use the batch conversion for native movement quantities, batch prices and stock snapshot refresh. Preserve the store activation and product holds.

Files changed:

- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md
