fb12e2ed4e32f6e1dc04f4e0b5c572ea387870bd | hager yasser | 2026-12-20 | ab_sales_cashier/FIX: round payment and refund totals to store currency precision

- Validate cashier allocations against the amount displayed at the store's currency precision.

Files changed:
- `models/journal_workflow.py`
- `changelog.d/2026-12-20-settlement-currency-rounding.md`

Current changes before commit:

- Show the delivery employee on delivery bills. Cashiers can assign or replace a working employee before payment using **Change Delivery**.
- Save the assignment separately from payment. Check the cashier session and store, and reject changes if another cashier has paid the bill or changed the assignment.
- Keep keyboard shortcuts inside the picker and provide English and Arabic labels and messages.

Files changed:
- `models/ab_sales_cashier_api.py`
- `static/src/cashier/cashier_action.js`
- `static/src/cashier/cashier_action.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-20-delivery-employee.md`

Validation:
- Installed the cashier and employee access integration and upgraded `ab_sales_cashier` in an isolated Odoo 19 database. Both Arabic catalogs passed `msgfmt --check-format`.
- Verified employee eligibility, cashier permissions, store scope, payment locking and duplicate payment protection in Odoo.
- Tested English and Arabic cashier screens in Chrome, including cancellation, assignment, replacement, reload, pickup and return exclusions, two-window conflicts and a single successful payment retaining the delivery employee.
