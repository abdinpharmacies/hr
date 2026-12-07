# Shared CRM workspace

Baseline inspected: 2c41fb39dca04f169eb6cdc4e174346986e77526 | Alhassan Hossny | 2026-12-03 | ab_crm_whatsapp_workspace/FIX: preserve integrations without staff-list provisioning

Current changes before commit:

- Keep WhatsApp history, templates and dispatch bound to the authorized source account without CRM ownership filters.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `models/account.py`
- `models/gateway.py`
- `models/history.py`
- `models/workspace.py`
- `security/record_rules.xml`
