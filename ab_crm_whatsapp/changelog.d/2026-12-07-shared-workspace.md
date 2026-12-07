# Shared CRM workspace

Baseline inspected: 60255633e05689d3fe762dab5721298d9d63c2db | Alhassan Hossny | 2026-11-05 | ab_crm_whatsapp/feat: add WhatsApp reply-window and receipt capabilities

Current changes before commit:

- Align the addon version with the coordinated shared CRM release; provider-specific reply-window behavior is unchanged.
- Coordinate version `19.0.2.0.0` with the explicit historical-data migration. No production deployment is included.
- See [transition validation](../../docs/schema/crm-shared-workspace-transition.md) for local results and runtime status.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-07-shared-workspace.md`
