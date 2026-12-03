496fb97195b3bef5d891538f9848332b3436cf5d | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Serve store-specific stock and reviewed purchase receipts from Central.
- Support native inventory activation for an enrolled store.

Files changed:

- ab_central_sync/controllers/main.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/workflow.md

Current changes before commit:

- Define the target Branch and Central API cycle with one shared Read Only or Read & Write policy per model; Doctors and Customers start Read & Write.
- Specify credential binding, branch isolation, controlled operations, replication acknowledgments and durable recovery without enabling runtime features.
- Define staged implementation gates and acceptance scenarios, linked from the README and active workflow.
- Preserve existing uncommitted receipt work: version 19.0.5.1.1, completion of converted pending purchase movements, and its workflow documentation.

Files changed:

- ab_central_sync/API_CYCLE.md
- ab_central_sync/README.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-01-api-cycle-specification.md
- ab_central_sync/__manifest__.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/changelog.d/2026-12-01-converted-pending-receipts.md
