# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 3980aa34 | Hossam Elsheikh | 2026-11-09 | Revert "fix(ab_employee_access_sales): preserve employee session context in native returns"

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_employee_access_sales/tests/__init__.py`
- `ab_employee_access_sales/tests/test_ab_employee_access_sales_api.py`
