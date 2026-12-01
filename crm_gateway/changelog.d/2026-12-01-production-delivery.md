# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 21a0f0ea | Alhassan Hossny | 2026-11-05 | crm_gateway/feat: add durable webhook intake and delivery workers

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `crm_gateway/tests/test_gateway.py`
- `crm_gateway/tests/test_odoo.py`
