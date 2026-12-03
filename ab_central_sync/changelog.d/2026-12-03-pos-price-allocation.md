2026bebb | Hossam Elsheikh | 2026-12-02 | ab_central_sync/refactor connection

- Updated connection setup and replica-scoped central inventory access.

Files changed:

- ab_central_sync/README.md
- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-02-connection-menus.md
- ab_central_sync/changelog.d/2026-12-02-live-central-stock.md
- ab_central_sync/changelog.d/2026-12-02-replica-sales-api.md
- ab_central_sync/controllers/main.py
- ab_central_sync/guide.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/access.py
- ab_central_sync/models/cache.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/rollout.py
- ab_central_sync/models/sales.py
- ab_central_sync/models/store_ledger.py
- ab_central_sync/security/record_rules.xml
- ab_central_sync/views/enrollment.xml
- ab_central_sync/views/operations.xml
- ab_central_sync/views/rollout.xml
- ab_central_sync/workflow.md

Current changes before commit:

- Use the originating branch’s recorded Priced setting during authenticated sale processing and validate the charged price against central stock.
- Document central-first deployment and checkout behavior.

Files changed:

- ab_central_sync/changelog.d/2026-12-03-pos-price-allocation.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/sales.py
- ab_central_sync/workflow.md
