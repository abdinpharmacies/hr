Current changes before commit:

- Accept RPC-capable synchronization user keys on ordinary JSON-2 routes under the user's normal Odoo permissions. Dedicated gateway and handover checks remain in place.

Files changed:
- ab_central_sync/__manifest__.py
- ab_central_sync/models/gateway_inventory.py
- ab_central_sync/API_CYCLE.md
- ab_central_sync/changelog.d/2026-12-05-standard-json2.md

4a20480e4 | emadco88 | 2026-12-05 | ab_central_sync: allow enrolled branch keys on cashier handover routes

- Added authenticated access to the cashier handover transport.

Files changed:
- ab_central_sync/__manifest__.py
- ab_central_sync/models/gateway_inventory.py
- ab_central_sync/changelog.d/2026-12-05-wallet-handover.md
