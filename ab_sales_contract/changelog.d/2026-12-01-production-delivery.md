# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 910e8697 | Hossam Elsheikh | 2026-10-25 | ab_sales_contract/allow contract inputs in callcenter submissions

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_sales_contract/tests/__init__.py`
- `ab_sales_contract/tests/test_ab_sales_contract_store_restriction.py`
- `ab_sales_contract/tests/test_ab_sales_return_contract.py`
