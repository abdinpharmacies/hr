# Validate POS scope for native requests

Previous module commit: 250b2bd6 | Alhassan Hossny | 2026-12-01 | ab_employee_access_sales/REMOVE: exclude development tests from production delivery

Current changes before commit:

- Validate employee PIN and store permissions for sign-in, unlock, and store switching.
- Check Branch write readiness when submitting sales and returns so authorized employees can start their POS session before a connection is configured.
- Pass the selected Branch return batch through the employee-authorized Bill Wizard.

Validation:

- On an isolated Odoo 19 database, an employee could sign in, reconnect, unlock, and switch between authorized stores without a Branch connection. The checks also covered an invalid PIN, an out-of-scope store, and a refused sale submission.

Files changed:

- `ab_employee_access_sales/changelog.d/2026-12-10-native-callcenter-pos.md`
- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`
- `ab_employee_access_sales/models/ab_sales_pos_api.py`
- `ab_employee_access_sales/models/ab_sales_return_ui_api_inherit.py`
