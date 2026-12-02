# ab_central_sync

36743d13 | Hossam Elsheikh | 2026-12-02 |  ab_central_sync: Verify seeded stock and scope transaction replay to the originating branch

- Verified seeded openings and replayed operations in their originating branch.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-fresh-branch.md
- ab_central_sync/controllers/main.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/rollout.py
- ab_central_sync/models/sales.py
- ab_central_sync/views/rollout.xml
- ab_central_sync/workflow.md

Current changes before commit:

- Bind a fresh store on its first authenticated connection and use its saved movements as stock.
- Enable new purchases after connection and preserve historical documents and stock quantities.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-live-central-stock.md
- ab_central_sync/controllers/main.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/rollout.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md
