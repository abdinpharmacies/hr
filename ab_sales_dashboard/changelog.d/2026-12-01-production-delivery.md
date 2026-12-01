# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 3ca44bd7 | hossam elsheikh | 2026-10-21 | ab_sales_dashboard:fix_translation

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_sales_dashboard/tests/__init__.py`
- `ab_sales_dashboard/tests/test_sales_dashboard.py`
