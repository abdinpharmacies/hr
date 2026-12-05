468969fe7 | emadco88 | 2026-12-05 | ab_central_sync/ UPD without stock reconciliation

Current changes before commit:
- Provide authenticated one-product totals across all active sale-enabled stores without exposing batches or broadening transaction access.

Files changed:
- ab_central_sync/controllers/gateway.py
- ab_central_sync/models/branch_sales.py
- ab_central_sync/__manifest__.py
- ab_central_sync/API_SETUP.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-05-chain-store-totals.md
