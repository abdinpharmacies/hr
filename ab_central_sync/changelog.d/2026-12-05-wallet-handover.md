Current changes before commit:

- Allow the enrolled synchronization key on the four named cashier handover routes. The cashier controller separately requires its dedicated transport permission and the bound store scope.

Files changed:

- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-05-wallet-handover.md
- ab_central_sync/models/gateway_inventory.py

08983de8e | emadco88 | 2026-12-05 | ab_central_sync/ FIX inventory lookup

- Refine Central stock lookup and store totals.

Files changed:

- ab_central_sync/API_SETUP.md
- ab_central_sync/__manifest__.py
- ab_central_sync/changelog.d/2026-12-05-chain-store-totals.md
- ab_central_sync/controllers/gateway.py
- ab_central_sync/models/branch_sales.py
- ab_central_sync/workflow.md
