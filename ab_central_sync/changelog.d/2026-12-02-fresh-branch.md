# ab_central_sync

d9dc8f7a | Hossam Elsheikh | 2026-12-02 | ab_central_sync: Activate branches from verified central openings

- Verify central openings and enroll branches from cutoff reports.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-employee-stock-permissions.md
- ab_central_sync/changelog.d/2026-12-02-inventory-rollout.md
- ab_central_sync/changelog.d/2026-12-02-transfers.md
- ab_central_sync/controllers/main.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/product.py
- ab_central_sync/models/replication.py
- ab_central_sync/models/rollout.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/security/ir.model.access.csv
- ab_central_sync/security/record_rules.xml
- ab_central_sync/views/rollout.xml
- ab_central_sync/workflow.md

Current changes before commit:

- Verify completed central seed quantities per store, product and batch and bind a fresh branch to its authorized replica at serial zero.
- Scope incoming sales and returns to the authenticated store when central serves several replicas.
- Accept snapshot acknowledgments before enabling stock operations and expose enrollment errors to the branch.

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
