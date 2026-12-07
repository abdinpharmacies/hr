# Shared CRM workspace

Baseline inspected: a4272a456fb84d8207589aee4978a49c64e03a4a | Alhassan Hossny | 2026-11-05 | ab_crm_gateway/feat: add authenticated CRM integration API

Current changes before commit:

- Remove CRM company/branch requirements from authenticated customer ingestion while preserving service authorization.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `models/gateway.py`
