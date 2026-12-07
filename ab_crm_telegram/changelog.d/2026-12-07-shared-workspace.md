# Shared CRM workspace

Baseline inspected: 2f6d1a4046b0e60622bc6917cad4e3ae49f8664f | Alhassan Hossny | 2026-12-01 | ab_crm_telegram/FIX: share account eligibility locks during dispatch

Current changes before commit:

- Keep dispatch eligibility bound to the Telegram account and source channel without CRM ownership checks.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
- `models/account.py`
