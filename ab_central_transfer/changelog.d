# ab_central_transfer

Current changes before commit:

- Authorize transfers through the native sales Inventory Writer key and the enrolled store. Remove the transfer groups and separate API user setting.
- List eligible partner stores served by an active replica in the same company. Report the failed store or enrollment check when central denies access.

Files changed:

- ab_central_transfer/__manifest__.py
- ab_central_transfer/changelog.d
- ab_central_transfer/controllers/transfer.py
- ab_central_transfer/models/transfer.py
- ab_central_transfer/security/groups.xml
- ab_central_transfer/views/replica.xml

45f15236 | Hossam Elsheikh | 2026-12-02 | ab_central_transfer/refactoring-not ready yet

- Authorize transfer calls and eligible partner stores through the replica sales-store scope.
- Include posted central batches in transfers for live stores.

Files changed:

- ab_central_transfer/changelog.d
- ab_central_transfer/controllers/transfer.py
- ab_central_transfer/models/transfer.py

74e1fb34 | Hossam Elsheikh | 2026-12-02 | ab_central_transfer: Require rollout readiness for transfer partners

- Required ready transfer partners.

Files changed:

- ab_central_transfer/__init__.py
- ab_central_transfer/__manifest__.py
- ab_central_transfer/changelog.d
- ab_central_transfer/controllers/__init__.py
- ab_central_transfer/controllers/transfer.py
- ab_central_transfer/i18n/ar.po
- ab_central_transfer/i18n/ar_001.po
- ab_central_transfer/models/__init__.py
- ab_central_transfer/models/transfer.py
- ab_central_transfer/security/groups.xml
- ab_central_transfer/security/ir.model.access.csv
- ab_central_transfer/views/replica.xml
