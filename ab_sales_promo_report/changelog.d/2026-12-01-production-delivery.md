# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 99fd9492 | Hossam Elsheikh | 2026-10-20 | ab_sales_promo_report/refactor: report recorded promotions from local callcenter invoices

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_sales_promo_report/tests/__init__.py`
- `ab_sales_promo_report/tests/test_sales_promo_report.py`
