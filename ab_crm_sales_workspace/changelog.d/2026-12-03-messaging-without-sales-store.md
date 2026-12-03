# Messaging without a sales store

Latest committed baseline: f84738de | Alhassan Hossny | 2026-12-03 | ab_crm_sales_workspace/IMP: move chatter action log under inbox

Current changes before commit:

- Allow Telegram activation and authorized inbox access without an intake sales store.
- Preserve company, branch membership and configured store restrictions.
- Require sales configuration for POS customer operations and order handoff, including implicit POS store selection.
- Keep invoicing deferred for the production Callcenter intake.

Files changed:

- `__manifest__.py`
- `models/workspace.py`
- `models/directory.py`
- `models/pos_handoff.py`
- `changelog.d/2026-12-03-messaging-without-sales-store.md`

Validation: pre-deployment test execution waived by the operator. Python syntax and whitespace checked; deployment health checks follow installation. No new source UI strings.
