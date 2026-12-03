364e19bc64c139f5873dee12061e98b95a1bc7eb | Hossam Elsheikh | 2026-12-03 | ab_central_sync/refactor priced products

Current changes before commit:

- Document durable database-only Model API requests and removal of per-request JSON exports.
- Preserve Inventory Sync runtime, shared authentication, model retry and replication behavior.
- Mark earlier filesystem recovery verification as historical and record the initial Central schema blocker and its later resolution.
- Adapt Model API authentication to current shared Inventory helper signatures and retain its authorized-store scope.
- Resolve an existing model-import merge conflict, retaining both current Inventory imports and the Model API imports so Central can load.

Files changed:

- ab_central_sync/API_SETUP.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-03-database-only-model-queue.md
- ab_central_sync/models/__init__.py
- ab_central_sync/models/gateway_policy.py
