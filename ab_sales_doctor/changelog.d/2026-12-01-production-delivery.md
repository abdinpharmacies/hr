# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: e6f451da | Hossam Elsheikh | 2026-10-25 | ab_sales_doctor/preserve prescription fields during submission

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_sales_doctor/tests/__init__.py`
- `ab_sales_doctor/tests/test_doctor_prescription.py`
