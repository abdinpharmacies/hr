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

- Use the replica sales-store assignment when authenticating inventory requests and replaying sales and returns.
- Check matching store codes during connection and support keys issued for a specific replica.

Files changed:

- ab_central_sync/README.md
- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-replica-sales-api.md
- ab_central_sync/controllers/main.py
- ab_central_sync/guide.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/access.py
- ab_central_sync/models/cache.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/rollout.py
- ab_central_sync/models/sales.py
- ab_central_sync/security/record_rules.xml
- ab_central_sync/workflow.md
