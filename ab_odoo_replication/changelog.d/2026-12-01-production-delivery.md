# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: cf76eb46 | emadco88 | 2026-10-08 | ab_odoo_replication/ FIX from pos19 checked out

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_odoo_replication/tests/__init__.py`
- `ab_odoo_replication/tests/test_replication_override.py`
