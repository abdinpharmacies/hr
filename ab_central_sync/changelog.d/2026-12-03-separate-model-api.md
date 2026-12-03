496fb97195b3bef5d891538f9848332b3436cf5d | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Preserve the existing Inventory Sync baseline.

Files changed:

- ab_central_sync/controllers/main.py

Current changes before commit:

- Add a separate Model API namespace with compatibility aliases and the existing authentication handler.
- Preserve inventory runtime files and document central-first models, accounting safety and verified recovery.

Files changed:

- ab_central_sync/controllers/gateway.py
- ab_central_sync/__manifest__.py
- ab_central_sync/API_SETUP.md
- ab_central_sync/API_CYCLE.md
- ab_central_sync/README.md
- ab_central_sync/workflow.md
