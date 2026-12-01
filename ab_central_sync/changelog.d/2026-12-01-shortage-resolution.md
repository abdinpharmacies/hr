496fb971 | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Added store-level synchronization and live purchase receipt processing.

Current changes before commit:

- Serve scoped, live shortage reviews to the enrolled replica. Record each confirmed issue with its branch user and batch, and keep branch-origin sales audit-only on central.

- Link the shortage report to rejected incoming sales and accepted incoming sales to their own shortages.
- Return confirmed late issues for the authenticated store and original branch lines on request. Document the store 29 acceptance test.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-01-shortage-resolution.md
- ab_central_sync/controllers/main.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/sales.py
- ab_central_sync/models/shortage.py
- ab_central_sync/views/operations.xml
- ab_central_sync/workflow.md
