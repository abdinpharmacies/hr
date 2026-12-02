# ab_central_sync

933f3ea5 | hossam elsheikh | 2026-12-01 | ab_central_sync: Expose branch shortage reconciliation and sync batch conversions

- Enable central reconciliation of branch-reported shortages and verify batch conversions.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-01-shortage-resolution.md
- ab_central_sync/changelog.d/2026-12-01-unified-units.md
- ab_central_sync/controllers/main.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/sales.py
- ab_central_sync/models/shortage.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/views/operations.xml
- ab_central_sync/workflow.md

Current changes before commit:

- Stage, validate and activate multiple stores using posted openings. Track cutoff ownership, physical stock acknowledgment and per-store review.
- Include branch-managed transfer movements in the native stock workflow.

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
