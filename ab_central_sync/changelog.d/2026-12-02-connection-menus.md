# ab_central_sync

36743d13 | Hossam Elsheikh | 2026-12-02 |  ab_central_sync: Verify seeded stock and scope transaction replay to the originating branch

- Verify central openings and post branch transactions in the originating store.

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

- Use the existing Sales replica settings for setup and scope the historical rollout action to the selected replicas.
- Move the synchronization journal under Sales configurations and remove duplicate setup menus.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-connection-menus.md
- ab_central_sync/models/rollout.py
- ab_central_sync/views/enrollment.xml
- ab_central_sync/views/operations.xml
- ab_central_sync/views/rollout.xml
- ab_central_sync/workflow.md
