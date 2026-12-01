# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 397efa5b | Hossam Elsheikh | 2026-11-09 | Revert "feat(ab_sales): support native branch bills, returns, and central inventory status"

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `ab_sales/__manifest__.py`
- `ab_sales/models/ab_sales_branch_rpc_config.py`
- `ab_sales/tests/__init__.py`
- `ab_sales/tests/test_bill_wizard_product_filter.py`
- `ab_sales/tests/test_inventory_total_balance.py`
- `ab_sales/tests/test_pos_price_badges.py`
- `ab_sales/tests/test_sales_per_day.py`
- `ab_sales/tests/test_total_return_invoice.py`
- `ab_sales/tests/test_unavailable_reason_required.py`
