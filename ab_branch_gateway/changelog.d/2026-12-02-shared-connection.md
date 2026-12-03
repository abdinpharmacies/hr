Initial implementation | hagerYasser | 2026-12-02 | Branch model gateway

Files changed:


Current changes before commit:

- Remove the Settings tab, use shared inventory parameters, retain System Parameters encryption and refresh policies through Connect to Central.

Files changed:

- ab_branch_gateway/README.md
- ab_branch_gateway/__init__.py
- ab_branch_gateway/__manifest__.py
- ab_branch_gateway/changelog.d/2026-12-01-api-cycle.md
- ab_branch_gateway/changelog.d/2026-12-02-shared-connection.md
- ab_branch_gateway/i18n/ar.po
- ab_branch_gateway/i18n/ar_001.po
- ab_branch_gateway/models/__init__.py
- ab_branch_gateway/models/accounting.py
- ab_branch_gateway/models/capture.py
- ab_branch_gateway/models/connection.py
- ab_branch_gateway/models/doctor.py
- ab_branch_gateway/models/gateway.py
- ab_branch_gateway/models/replication.py
- ab_branch_gateway/security/ir.model.access.csv
- ab_branch_gateway/security/security.xml
- ab_branch_gateway/views/gateway.xml
