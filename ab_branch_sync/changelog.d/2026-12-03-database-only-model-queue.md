40c468f3b67d3be33c28b9be4319f1f7e127dae4 | Hossam Elsheikh | 2026-12-03 | ab_branch_sync/priced refactor

Current changes before commit:

- Document database-only Model API request storage; Inventory runtime behavior is unchanged.
- Resolve version-only manifest conflict by retaining the current Git version, 19.0.8.1.0, so the gateway dependency can load.

Files changed:

- ab_branch_sync/__manifest__.py
- ab_branch_sync/workflow.md
- ab_branch_sync/changelog.d/2026-12-03-database-only-model-queue.md
