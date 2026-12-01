0687472d | emadco88 | 2026-11-11 | NEW INIT from dev-central19

- Added the central synchronization service and enrollment workflow.

Files changed:

- ab_central_sync/AGENTS.md
- ab_central_sync/README.md
- ab_central_sync/__init__.py
- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-11-03-central-sync-v2.md
- ab_central_sync/changelog.d/2026-11-03-central-sync.md
- ab_central_sync/changelog.d/2026-11-04-scoped-pilot.md
- ab_central_sync/changelog.d/2026-11-04-xml-upgrade.md
- ab_central_sync/changelog.d/2026-11-05-api-key-retry.md
- ab_central_sync/changelog.d/2026-11-05-cache-and-reconciliation.md
- ab_central_sync/changelog.d/2026-11-05-canonical-product-uom.md
- ab_central_sync/changelog.d/2026-11-05-enrollment-diagnostics.md
- ab_central_sync/changelog.d/2026-11-05-inventory-authority.md
- ab_central_sync/changelog.d/2026-11-05-offline-pos-balance.md
- ab_central_sync/changelog.d/2026-11-05-optional-service-user.md
- ab_central_sync/changelog.d/2026-11-05-pairing-button.md
- ab_central_sync/changelog.d/2026-11-05-pos-connection.md
- ab_central_sync/changelog.d/2026-11-05-product-packaging.md
- ab_central_sync/changelog.d/2026-11-05-product-units-timer.md
- ab_central_sync/changelog.d/2026-11-05-role-split.md
- ab_central_sync/changelog.d/2026-11-08-branch-ledger-removal.md
- ab_central_sync/controllers/__init__.py
- ab_central_sync/controllers/main.py
- ab_central_sync/guide.md
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/models/__init__.py
- ab_central_sync/models/cache.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/models/inventory_units.py
- ab_central_sync/models/operation.py
- ab_central_sync/models/product.py
- ab_central_sync/models/replication.py
- ab_central_sync/models/sales.py
- ab_central_sync/security/ir.model.access.csv
- ab_central_sync/security/record_rules.xml
- ab_central_sync/security/security_groups.xml
- ab_central_sync/views/enrollment.xml
- ab_central_sync/views/operations.xml
- ab_central_sync/views/reconciliation.xml
- ab_central_sync/wizard/__init__.py
- ab_central_sync/wizard/sale_reconciliation.py
- ab_central_sync/workflow.md

Current changes before commit:

- Authenticate the branch and its explicit store scope on a legacy ledger. Report stock availability at connection time and continue to require native inventory for every stock request.
- Document installation and branch enrollment on legacy and converted central databases.

Files changed:

- ab_central_sync/changelog.d/2026-11-29-legacy-sync-install.md
- ab_central_sync/controllers/main.py
- ab_central_sync/models/enrollment.py
- ab_central_sync/workflow.md
