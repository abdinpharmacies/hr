# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 4a76e326 | emadco88 | 2026-08-24 | ab_stock_report/ FIX view and show only has_working_balance

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_stock_report/tests/__init__.py`
- `ab_stock_report/tests/test_stock_report_sales_query.py`
