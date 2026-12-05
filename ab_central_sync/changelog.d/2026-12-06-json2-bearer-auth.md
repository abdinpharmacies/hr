Current changes before commit:

- Avoid a false 403 on valid JSON-2 bearer requests when the worker's user-group cache is cold. Accepted routes use standard key validation before normal endpoint authorization.

Files changed:
- ab_central_sync/models/gateway_inventory.py
- ab_central_sync/changelog.d/2026-12-06-json2-bearer-auth.md

ddd12d66e | emadco88 | 2026-12-05 | ab_central_sync/ FIX replication wiht inventory writer

- Removed the retired wallet download endpoint from the handover route list.

Files changed:
- ab_central_sync/models/gateway_inventory.py
- ab_central_sync/changelog.d/2026-12-05-ordinary-wallet-replication.md
