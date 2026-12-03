496fb97195b3bef5d891538f9848332b3436cf5d | Hossam Elsheikh | 2026-12-01 | ab_central_sync: Sync stock by store and process live purchase receipts

- Preserve the inventory and payment-status synchronization baseline.

Files changed:

- ab_central_sync/workflow.md

Current changes before commit:

- Document the verified actual local database cycle, retained business records, required permissions and repeatable manual test.
- Explain existing retry/model jobs, approved automatic scheduling, branch-scoped Customer policy and the native POS Customer correction.
- Distinguish Branch cash records from Central payment statuses and separately posted journal requests.

Files changed:

- ab_central_sync/API_CYCLE.md
- ab_central_sync/workflow.md
